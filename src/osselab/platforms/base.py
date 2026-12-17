"""Platforms: motion + schedule + instruments."""

from __future__ import annotations

from collections.abc import Callable, Iterable

import numpy as np
import pandas as pd

from ..core.obs import concat_obs_tables, empty_obs_table
from ..core.window import TimeWindow
from ..instruments import Instrument
from ..motion.base import Motion, Trajectory
from ..schedule import Schedule

_REGISTRY: dict[str, type[Platform]] = {}


def register_platform(name: str) -> Callable[[type[Platform]], type[Platform]]:
    """Class decorator: make a platform available by *name*.

    The name becomes the class's ``platform_type``, which fills the
    ``platform_type`` column of its observations and will be the ``type:``
    key in YAML configs.

    Examples
    --------
    >>> @register_platform("auv")
    ... class AUV(Platform):
    ...     ...
    """

    def decorate(cls: type[Platform]) -> type[Platform]:
        if name in _REGISTRY and _REGISTRY[name] is not cls:
            raise ValueError(
                f"platform type {name!r} is already registered to "
                f"{_REGISTRY[name].__qualname__}."
            )
        cls.platform_type = name
        _REGISTRY[name] = cls
        return cls

    return decorate


def get_platform(name: str) -> type[Platform]:
    """Return the platform class registered as *name*."""
    try:
        return _REGISTRY[name]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY)) or "none"
        raise KeyError(f"no platform type {name!r}; registered types: {known}.") from None


def registered_platforms() -> list[str]:
    """Names of every registered platform type."""
    return sorted(_REGISTRY)


@register_platform("custom")
class Platform:
    """An observing platform, built from three parts.

    * ``motion`` says where it is (:mod:`osselab.motion`).
    * ``schedule`` says when it samples (:mod:`osselab.schedule`).
    * ``instruments`` say what each sample records
      (:class:`~osselab.instruments.Instrument`).

    Use this class directly for a one-off platform, or subclass it (and
    register the subclass with :func:`register_platform`) for a reusable
    preset such as :class:`~osselab.platforms.ocean.Mooring`.

    Parameters
    ----------
    motion : Motion
    schedule : Schedule
    instruments : iterable of Instrument
    platform_id : str, optional
        Unique name within a network.  :class:`~osselab.network.Network`
        assigns one when it is missing.  Give one explicitly when the
        platform's random draws must not depend on the other platforms in
        the network.
    """

    platform_type: str = "custom"

    def __init__(
        self,
        motion: Motion,
        schedule: Schedule,
        instruments: Iterable[Instrument],
        platform_id: str | None = None,
    ):
        if not isinstance(motion, Motion):
            raise TypeError(f"motion must be a Motion; got {type(motion).__name__}.")
        if not isinstance(schedule, Schedule):
            raise TypeError(f"schedule must be a Schedule; got {type(schedule).__name__}.")
        instruments = tuple(instruments)
        if not instruments:
            raise ValueError("a platform needs at least one instrument.")
        for inst in instruments:
            if not isinstance(inst, Instrument):
                raise TypeError(
                    f"instruments must be Instrument objects; got {type(inst).__name__}."
                )
        self.motion = motion
        self.schedule = schedule
        self.instruments = instruments
        self.platform_id = platform_id

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> Trajectory:
        """Draw this platform's path over *window* (see :mod:`osselab.motion`)."""
        return self.motion.realize(window, rng)

    def observe(self, window: TimeWindow, trajectory: Trajectory) -> pd.DataFrame:
        """Observation table for this platform along *trajectory*.

        Override this in a subclass whose samples are not simply "every
        instrument at every scheduled time", such as a float that only
        profiles at the end of each cycle.
        """
        return self.observe_with(window, trajectory, self.schedule, self.instruments)

    def observe_with(self, window: TimeWindow, trajectory: Trajectory, schedule: Schedule,
                     instruments: Iterable[Instrument]) -> pd.DataFrame:
        """Observe along *trajectory* with any schedule and instruments.

        Samples where the trajectory is inactive are dropped.  Subclasses
        with more than one sampling pattern (a ship's underway sensors and
        its profile drops) call this once per pattern.
        """
        times = schedule.times(window)
        times = times[trajectory.active(times)] if len(times) else times
        if len(times) == 0:
            return empty_obs_table()
        lon, lat = trajectory.positions(times)
        vertical = trajectory.vertical(times)
        return self._finish(
            inst.observe(times, lon, lat, vertical) for inst in instruments
        )

    def _finish(self, parts: Iterable[pd.DataFrame]) -> pd.DataFrame:
        """Concatenate instrument rows and fill in the platform columns."""
        table = concat_obs_tables(
            p.assign(platform_id=None, platform_type=None) for p in parts
        )
        table["platform_id"] = self.platform_id
        table["platform_type"] = self.platform_type
        return table

    def track(self, trajectory: Trajectory, times) -> pd.DataFrame:
        """Where the platform is at *times* along *trajectory*: a track table.

        Columns are :data:`~osselab.core.obs.TRACK_COLUMNS`.  Uses the same
        trajectory as :meth:`observe`, so a track evaluated at the sample
        times passes through the observations.
        """
        times = np.asarray(times, dtype="datetime64[ns]")
        n = len(times)
        lon, lat = trajectory.positions(times) if n else (np.empty(0), np.empty(0))
        vertical = trajectory.vertical(times) if n else None
        phase = trajectory.phase(times) if n else None
        return pd.DataFrame({
            "time": times,
            "longitude": np.asarray(lon, dtype=float),
            "latitude": np.asarray(lat, dtype=float),
            "vertical": np.full(n, np.nan) if vertical is None
            else np.asarray(vertical, dtype=float),
            "active": np.asarray(trajectory.active(times), dtype=bool) if n
            else np.empty(0, dtype=bool),
            "phase": np.full(n, None, dtype=object) if phase is None
            else np.asarray(phase, dtype=object),
            "platform_id": self.platform_id,
            "platform_type": self.platform_type,
        })

    def sample(self, window: TimeWindow, rng: np.random.Generator) -> pd.DataFrame:
        """Realize a path and observe along it, in one step."""
        return self.observe(window, self.realize(window, rng))

    def __repr__(self) -> str:
        return (
            f"{type(self).__name__}(platform_id={self.platform_id!r}, "
            f"motion={self.motion!r}, schedule={self.schedule!r}, "
            f"instruments={len(self.instruments)})"
        )
