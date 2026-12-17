"""Networks: platforms over a time window and region, or a saved table."""

from __future__ import annotations

import logging
import zlib
from abc import ABC, abstractmethod
from collections.abc import Iterable

import numpy as np
import pandas as pd

from .core.geo import wrap_lon_180
from .core.obs import OBS_COLUMNS, TRACK_COLUMNS, concat_obs_tables, validate_obs_table
from .core.region import Region
from .core.window import TimeWindow, to_timedelta, to_timestamp
from .motion.base import Trajectory
from .platforms.base import Platform

log = logging.getLogger(__name__)


class BaseNetwork(ABC):
    """What every network offers, given its observation table.

    Subclasses implement :meth:`generate` and set ``window``.  Every network
    implements dartobsgen's ``NetworkProvider`` protocol
    (:meth:`entries_for_window`), so it can be passed straight to
    ``dartobsgen.PerfectModelSource(obs_network=...)``.
    """

    window: TimeWindow

    @abstractmethod
    def generate(self) -> pd.DataFrame:
        """The observation table (see :mod:`osselab.core.obs`); a copy."""

    def metadata(self) -> dict[str, str]:
        """Facts about the network saved alongside its table."""
        from . import __version__

        return {
            "osselab_version": __version__,
            "window_start": self.window.start.isoformat(),
            "window_end": self.window.end.isoformat(),
        }

    def __len__(self) -> int:
        return len(self.generate())

    def summary(self) -> pd.DataFrame:
        """Observation counts by platform type and obs type."""
        t = self.generate().fillna({"platform_type": ""})
        return t.groupby(["platform_type", "type"]).size().rename("n_obs").reset_index()

    def obs_types(self) -> list[str]:
        """Every DART obs type in the network, sorted."""
        return sorted(self.generate()["type"].unique())

    # ------------------------------------------------------------------
    # Output
    # ------------------------------------------------------------------

    def write_obs_seq(self, path) -> None:
        """Write every observation to one DART obs_seq file (see :mod:`osselab.io.obs_seq`)."""
        from .io.obs_seq import write_obs_seq

        write_obs_seq(self.generate(), path)

    def save(self, path) -> None:
        """Save the observation table (see :func:`osselab.io.table.save_table`)."""
        from .io.table import save_table

        save_table(self.generate(), path, metadata=self.metadata())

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


class Network(BaseNetwork):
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

    def tracks(self, dt="1h", times=None) -> pd.DataFrame:
        """Where every platform is over the window: a track table.

        Columns are :data:`~osselab.core.obs.TRACK_COLUMNS`, one row per
        platform per time, sorted by time then platform id.  Positions come
        from the same realized trajectories as :meth:`generate`, so tracks
        and observations always agree.  Tracks are not clipped to the
        region; ``active`` says whether the platform is deployed.

        Parameters
        ----------
        dt : timedelta-like
            Spacing of the times, from the window start to its end.
        times : array-like of datetimes, optional
            Exact times to use instead of ``dt``.
        """
        if times is None:
            times = pd.date_range(self.window.start, self.window.end, freq=to_timedelta(dt))
        times = np.asarray(pd.DatetimeIndex(np.atleast_1d(times)), dtype="datetime64[ns]")
        trajs = self.trajectories()
        parts = []
        for pid, p in zip(self.platform_ids, self.platforms):
            t = p.track(trajs[pid], times)
            t["platform_id"] = pid
            parts.append(t)
        table = pd.concat(parts, ignore_index=True)[list(TRACK_COLUMNS)]
        table["longitude"] = wrap_lon_180(table["longitude"].to_numpy())
        return table.sort_values(["time", "platform_id"], kind="mergesort").reset_index(drop=True)

    def metadata(self) -> dict[str, str]:
        meta = super().metadata()
        meta.update(seed=str(self.seed), n_platforms=str(len(self.platforms)),
                    region=repr(self.region))
        return meta

    def __repr__(self) -> str:
        return (
            f"Network({self.window!r}, {len(self.platforms)} platform(s), "
            f"region={self.region!r}, seed={self.seed})"
        )


class TableNetwork(BaseNetwork):
    """A network given directly as an observation table.

    Use it to run a saved network again, or to turn the locations of a real
    observation file into a synthetic network::

        real = osselab.read_obs_seq("obs_seq.crocolake.out")
        network = TableNetwork(real)        # same places and times, new values

    Parameters
    ----------
    table : pandas.DataFrame
        An observation table.  Longitudes are wrapped to ``[-180, 180)`` and
        rows sorted by time.
    window : TimeWindow, optional
        Defaults to the span of the table's times.
    """

    def __init__(self, table: pd.DataFrame, window: TimeWindow | None = None):
        validate_obs_table(table)
        if len(table) == 0:
            raise ValueError("the table has no observations.")
        t = table[list(OBS_COLUMNS)].copy()
        t["longitude"] = wrap_lon_180(t["longitude"].to_numpy())
        t = t.sort_values("time", kind="mergesort").reset_index(drop=True)
        if window is None:
            start, end = t["time"].min(), t["time"].max()
            if end <= start:
                end = start + pd.Timedelta(seconds=1)
            window = TimeWindow(start, end)
        else:
            t = t[window.contains(t["time"].to_numpy())].reset_index(drop=True)
        self.window = window
        self._table = t

    @classmethod
    def load(cls, path, window: TimeWindow | None = None) -> TableNetwork:
        """Load a table saved with :meth:`BaseNetwork.save`, or read an obs_seq file."""
        from .io.table import load_table

        return cls(load_table(path), window=window)

    def generate(self) -> pd.DataFrame:
        return self._table.copy()

    def __repr__(self) -> str:
        return f"TableNetwork({len(self._table)} obs, {self.window!r})"
