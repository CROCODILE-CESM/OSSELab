"""A network: platforms over a time window and region."""

from __future__ import annotations

import logging
import zlib
from collections.abc import Iterable

import numpy as np
import pandas as pd

from .core.geo import wrap_lon_180
from .core.obs import OBS_COLUMNS, concat_obs_tables, validate_obs_table
from .core.region import Region
from .core.window import TimeWindow, to_timestamp
from .motion.base import Trajectory
from .platforms.base import Platform

log = logging.getLogger(__name__)


class Network:
    """A set of platforms observing over a time window and region.

    Parameters
    ----------
    window : TimeWindow
        Time span to generate observations for, both ends included.
    platforms : iterable of Platform
        The platforms.  A platform without a ``platform_id`` is given one,
        ``"<platform_type>-<n>"``, numbered in order within its type.
    region : Region, optional
        Observations outside it are dropped.  ``None`` keeps everything.
    seed : int
        Seed for every random draw.  Each platform gets its own generator,
        derived from the seed and the platform's id, so adding or removing
        one platform leaves the others' observations unchanged.  Auto-assigned
        ids depend on platform order, so give ids explicitly when that
        matters.

    Notes
    -----
    The network is built once, on first use, and cached.  Platforms should
    not be changed after the network is created.

    A ``Network`` implements dartobsgen's ``NetworkProvider`` protocol
    (:meth:`entries_for_window`), so it can be passed straight to
    ``dartobsgen.PerfectModelSource(obs_network=...)``.
    """

    def __init__(
        self,
        window: TimeWindow,
        platforms: Iterable[Platform],
        region: Region | None = None,
        seed: int = 0,
    ):
        if not isinstance(window, TimeWindow):
            raise TypeError(f"window must be a TimeWindow; got {type(window).__name__}.")
        if region is not None and not isinstance(region, Region):
            raise TypeError(f"region must be a Region; got {type(region).__name__}.")
        self.window = window
        self.region = region
        self.seed = int(seed)
        self.platforms: tuple[Platform, ...] = tuple(platforms)
        for p in self.platforms:
            if not isinstance(p, Platform):
                raise TypeError(f"platforms must be Platform objects; got {type(p).__name__}.")
        self.platform_ids: tuple[str, ...] = self._assign_ids()
        self._trajectories: dict[str, Trajectory] | None = None
        self._table: pd.DataFrame | None = None

    # ------------------------------------------------------------------
    # Identity and randomness
    # ------------------------------------------------------------------

    def _assign_ids(self) -> tuple[str, ...]:
        explicit = [p.platform_id for p in self.platforms if p.platform_id is not None]
        dupes = sorted({i for i in explicit if explicit.count(i) > 1})
        if dupes:
            raise ValueError(f"platform ids must be unique; repeated: {dupes}")
        taken = set(explicit)
        counters: dict[str, int] = {}
        ids = []
        for p in self.platforms:
            if p.platform_id is not None:
                ids.append(str(p.platform_id))
                continue
            n = counters.get(p.platform_type, 0)
            while f"{p.platform_type}-{n}" in taken:
                n += 1
            pid = f"{p.platform_type}-{n}"
            counters[p.platform_type] = n + 1
            taken.add(pid)
            ids.append(pid)
        return tuple(ids)

    def rng_for(self, platform_id: str) -> np.random.Generator:
        """The random generator for one platform.

        Depends only on the network seed and *platform_id*.
        """
        key = zlib.crc32(platform_id.encode("utf-8"))
        return np.random.default_rng(np.random.SeedSequence(self.seed, spawn_key=(key,)))

    # ------------------------------------------------------------------
    # Building the network
    # ------------------------------------------------------------------

    def trajectories(self) -> dict[str, Trajectory]:
        """Each platform's realized path, keyed by platform id."""
        if self._trajectories is None:
            self._trajectories = {
                pid: p.realize(self.window, self.rng_for(pid))
                for pid, p in zip(self.platform_ids, self.platforms)
            }
        return self._trajectories

    def generate(self) -> pd.DataFrame:
        """The network's observation table (see :mod:`osselab.core.obs`).

        Rows are sorted by time, then platform id.  Longitudes are in
        ``[-180, 180)``.  Returns a copy, so changing it does not change the
        network.
        """
        if self._table is None:
            trajs = self.trajectories()
            parts = []
            for pid, p in zip(self.platform_ids, self.platforms):
                t = p.observe(self.window, trajs[pid])
                t["platform_id"] = pid
                parts.append(t)
            table = concat_obs_tables(parts)
            table["longitude"] = wrap_lon_180(table["longitude"].to_numpy())
            keep = self.window.contains(table["time"].to_numpy())
            if self.region is not None:
                keep &= self.region.contains(
                    table["longitude"].to_numpy(), table["latitude"].to_numpy()
                )
            table = table[keep]
            table = table.sort_values(["time", "platform_id"], kind="mergesort")
            table = table.reset_index(drop=True)[list(OBS_COLUMNS)]
            validate_obs_table(table)
            self._table = table
        return self._table.copy()

    def __len__(self) -> int:
        return len(self.generate())

    def summary(self) -> pd.DataFrame:
        """Observation counts by platform type and obs type."""
        t = self.generate()
        return (
            t.groupby(["platform_type", "type"]).size().rename("n_obs").reset_index()
        )

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------

    def write_obs_seq(self, path) -> None:
        """Write every observation to one DART obs_seq file (see :mod:`osselab.io.obs_seq`)."""
        from .io.obs_seq import write_obs_seq

        write_obs_seq(self.generate(), path)

    def entries_for_window(self, date0, date1, ref_time, *, ref_is_state_time: bool):
        """dartobsgen ``NetworkProvider``: this window's observations.

        Selects observations with ``date0 < time <= date1``, the window
        convention dartobsgen and DART use, so with contiguous windows each
        observation lands in exactly one.

        Each entry's ``time_offset`` is its true time minus ``ref_time``.
        When ``ref_is_state_time`` is true, ``perfect_model_obs`` cannot
        advance the model, so every offset is set to zero: the observation
        keeps its position but takes the model state's time.  How far that
        moves the times is logged at INFO level on the ``osselab.network``
        logger.

        Requires dartobsgen, which provides ``ObsNetworkEntry``.
        """
        from dartobsgen import ObsNetworkEntry

        date0, date1, ref = to_timestamp(date0), to_timestamp(date1), to_timestamp(ref_time)
        t = self.generate()
        t = t[(t["time"] > date0) & (t["time"] <= date1)]
        if t.empty:
            return []

        offsets = (t["time"] - ref).dt.to_pytimedelta()
        if ref_is_state_time:
            shift = (t["time"] - ref).abs()
            log.info(
                "window (%s, %s]: %d obs moved to state time %s; "
                "time shift max %s, mean %s",
                date0, date1, len(t), ref, shift.max(), shift.mean(),
            )
            offsets = [pd.Timedelta(0).to_pytimedelta()] * len(t)

        return [
            ObsNetworkEntry(
                obs_type=obs_type,
                lat=float(lat),
                lon=float(lon),
                vertical=float(vert),
                vert_unit=vert_unit,
                obs_err_var=float(err),
                time_offset=off,
            )
            for obs_type, lat, lon, vert, vert_unit, err, off in zip(
                t["type"], t["latitude"], t["longitude"], t["vertical"],
                t["vert_unit"], t["obs_err_var"], offsets,
            )
        ]

    def __repr__(self) -> str:
        return (
            f"Network({self.window!r}, {len(self.platforms)} platform(s), "
            f"region={self.region!r}, seed={self.seed})"
        )
