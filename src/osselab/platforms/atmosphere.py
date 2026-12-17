"""Atmospheric observing platforms.

Default errors are placeholders typical of OSSE setups, not instrument
specifications; set ``sensors`` for your experiment.
"""

from __future__ import annotations

from collections.abc import Iterable

from ..core.window import TimeWindow
from ..instruments import Instrument
from ..motion.balloon import BalloonAscent, BalloonTrajectory
from ..motion.stationary import Stationary
from ..schedule import AtTimes, Every
from .base import Platform, register_platform

#: Radiosonde mandatory pressure levels, hPa.
MANDATORY_LEVELS_HPA: tuple[float, ...] = (
    1000, 925, 850, 700, 500, 400, 300, 250, 200, 150, 100, 70, 50, 30, 20, 10,
)
#: ``(obs_type, error_std)`` pairs.
RADIOSONDE_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("RADIOSONDE_TEMPERATURE", 1.0),
    ("RADIOSONDE_U_WIND_COMPONENT", 2.0),
    ("RADIOSONDE_V_WIND_COMPONENT", 2.0),
)
LAND_SFC_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("LAND_SFC_TEMPERATURE", 1.0),
    ("LAND_SFC_U_WIND_COMPONENT", 1.5),
    ("LAND_SFC_V_WIND_COMPONENT", 1.5),
)


@register_platform("radiosonde_station")
class RadiosondeStation(Platform):
    """A radiosonde site launching balloons at fixed times each day.

    Each balloon reports at each pressure level as it passes it, so every
    level has its own time (launch time plus the ascent to that level in the
    standard atmosphere) and its own position (drifted by the flight's
    wind).  See :class:`~osselab.motion.balloon.BalloonAscent`.

    Parameters
    ----------
    lon, lat : float
        Launch site, degrees.
    launch_times : iterable of str
        Launch times each day, UTC.
    levels_hPa : iterable of float
        Reporting pressure levels, hPa (written to the obs_seq in Pa).
    sensors : iterable of (str, float)
        ``(obs_type, error_std)`` pairs reported at every level.
    ascent_rate : float
        Balloon rise rate, m/s.
    burst_hPa : float
        Pressure where the balloon bursts; higher levels are not reported.
    wind_mean, wind_std
        Drift wind for each flight; see
        :class:`~osselab.motion.balloon.BalloonAscent`.
    instruments : iterable of Instrument, optional
        Full control.  Each must use ``vert_unit="pressure (Pa)"`` and fixed
        levels.
    platform_id : str, optional
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        launch_times: Iterable[str] = ("00:00", "12:00"),
        levels_hPa: Iterable[float] = MANDATORY_LEVELS_HPA,
        sensors: Iterable[tuple[str, float]] = RADIOSONDE_DEFAULT_SENSORS,
        ascent_rate: float = 5.0,
        burst_hPa: float = 10.0,
        wind_mean: tuple[float, float] = (0.0, 0.0),
        wind_std: float = 10.0,
        instruments: Iterable[Instrument] | None = None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            levels_pa = [float(p) * 100.0 for p in levels_hPa]
            instruments = [Instrument(t, "pressure (Pa)", levels_pa, err) for t, err in sensors]
        instruments = tuple(instruments)
        for inst in instruments:
            if inst.vert_unit != "pressure (Pa)" or inst.follows_platform:
                raise ValueError(
                    f"{inst.obs_type}: radiosonde instruments need "
                    "vert_unit='pressure (Pa)' and fixed levels."
                )
        launches = AtTimes(launch_times)
        super().__init__(
            motion=BalloonAscent(lon, lat, launches, ascent_rate=ascent_rate,
                                 burst_pressure=burst_hPa * 100.0,
                                 wind_mean=wind_mean, wind_std=wind_std),
            schedule=launches,
            instruments=instruments,
            platform_id=platform_id,
        )

    def observe(self, window: TimeWindow, trajectory: BalloonTrajectory):
        parts = []
        for inst in self.instruments:
            times, lon, lat, pressure = trajectory.level_crossings(inst.levels)
            parts.append(inst.observe_points(times, lon, lat, pressure))
        return self._finish(parts)


@register_platform("surface_station")
class SurfaceStation(Platform):
    """A fixed weather station reporting surface observations.

    Parameters
    ----------
    lon, lat : float
        Station position, degrees.
    elevation : float
        Station elevation in metres, written with ``vert_unit="surface (m)"``.
    every : timedelta-like
        Reporting interval.
    sensors : iterable of (str, float)
        ``(obs_type, error_std)`` pairs.
    anchor : datetime-like, optional
        A time the reports line up with (see :class:`~osselab.schedule.Every`).
    instruments : iterable of Instrument, optional
    platform_id : str, optional
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        elevation: float = 0.0,
        every="1h",
        sensors: Iterable[tuple[str, float]] = LAND_SFC_DEFAULT_SENSORS,
        anchor=None,
        instruments: Iterable[Instrument] | None = None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            instruments = [Instrument(t, "surface (m)", elevation, err) for t, err in sensors]
        super().__init__(
            motion=Stationary(lon, lat),
            schedule=Every(every, anchor=anchor),
            instruments=instruments,
            platform_id=platform_id,
        )
