"""Ocean observing platforms.

Every ocean preset writes depths as ``vert_unit="height (m)"``, in metres,
positive down.  DART's MOM6 interface accepts only that vertical type (it
stops with an error on any other), so surface measurements such as a
drifter's SST are written as a shallow depth,
:data:`NEAR_SURFACE_DEPTH`, rather than as ``"surface (m)"``.

Default errors are placeholders typical of OSSE setups, not instrument
specifications; set ``sensors`` for your experiment.  Salinity errors are
in kg/kg (0.1 psu = 1e-4), the unit DART's MOM6 interface uses.
"""

from __future__ import annotations

from collections.abc import Iterable

from ..core.geo import KNOT
from ..core.window import TimeWindow
from ..instruments import Instrument, profile
from ..motion.base import Trajectory
from ..motion.drift import RandomDrift
from ..motion.sawtooth import Sawtooth
from ..motion.stationary import Stationary
from ..motion.waypoint import WaypointTrack
from ..schedule import Every
from .base import Platform, register_platform

#: Depth, in metres, used for "surface" ocean measurements.
NEAR_SURFACE_DEPTH = 1.0

#: ``(obs_type, error_std)`` pairs.
MOORING_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("MOORING_TEMPERATURE", 0.2),
    ("MOORING_SALINITY", 1.0e-4),
)
FLOAT_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("FLOAT_TEMPERATURE", 0.2),
    ("FLOAT_SALINITY", 1.0e-4),
)
GLIDER_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("GLIDER_TEMPERATURE", 0.2),
    ("GLIDER_SALINITY", 1.0e-4),
)
DRIFTER_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("DRIFTER_TEMPERATURE", 0.2),
)
SHIP_UNDERWAY_SENSORS: tuple[tuple[str, float], ...] = (
    ("TEMPERATURE", 0.2),
    ("SALINITY", 1.0e-4),
)
XBT_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("XBT_TEMPERATURE", 0.2),
)

#: Depths (m) of a typical Argo profile, to 2000 m.
ARGO_DEPTHS: tuple[float, ...] = (
    5, 10, 20, 30, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 600, 700,
    800, 900, 1000, 1250, 1500, 1750, 2000,
)
#: Depths (m) of a typical XBT drop, to about 750 m.
XBT_DEPTHS: tuple[float, ...] = (
    5, 10, 20, 30, 50, 75, 100, 150, 200, 300, 400, 500, 600, 700,
)


@register_platform("mooring")
class Mooring(Platform):
    """A fixed mooring sampling a set of depths at a regular interval.

    Parameters
    ----------
    lon, lat : float
        Position in degrees.
    depths : iterable of float
        Sensor depths in metres (positive down).
    every : timedelta-like
        Sampling interval, e.g. ``"1h"``.
    sensors : iterable of (str, float), optional
        ``(obs_type, error_std)`` pairs, each measured at every depth.
        Ignored when ``instruments`` is given.
    instruments : iterable of Instrument, optional
        Full control: use these instead of ``depths`` and ``sensors``.
    anchor : datetime-like, optional
        A time the samples line up with (see :class:`~osselab.schedule.Every`).
    platform_id : str, optional
        See :class:`~osselab.platforms.base.Platform`.
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        depths: Iterable[float] = (10.0, 50.0, 100.0, 200.0, 500.0),
        every="1h",
        sensors: Iterable[tuple[str, float]] = MOORING_DEFAULT_SENSORS,
        instruments: Iterable[Instrument] | None = None,
        anchor=None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            instruments = profile(sensors, depths)
        super().__init__(
            motion=Stationary(lon, lat),
            schedule=Every(every, anchor=anchor),
            instruments=instruments,
            platform_id=platform_id,
        )


@register_platform("argo_float")
class ArgoFloat(Platform):
    """A profiling float: drifts at depth, profiles every cycle.

    The float drifts with :class:`~osselab.motion.drift.RandomDrift` and
    reports a profile, every depth at the same time and position, when it
    surfaces: at deployment and then every ``cycle``.

    Parameters
    ----------
    lon, lat : float
        Deployment position, degrees.
    deploy : datetime-like, optional
        Deployment time.  Defaults to the start of the network window.
    cycle : timedelta-like
        Time between profiles (10 days for core Argo).
    depths : iterable of float
        Profile depths in metres.  Depths below the sea floor give missing
        values in ``perfect_model_obs``.
    sensors : iterable of (str, float)
        ``(obs_type, error_std)`` pairs measured at every depth.
    diffusivity, timescale, mean_velocity
        Drift statistics; see :class:`~osselab.motion.drift.RandomDrift`.
    instruments : iterable of Instrument, optional
        Full control: use these instead of ``depths`` and ``sensors``.
    platform_id : str, optional
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        deploy=None,
        cycle="10D",
        depths: Iterable[float] = ARGO_DEPTHS,
        sensors: Iterable[tuple[str, float]] = FLOAT_DEFAULT_SENSORS,
        diffusivity: float = 1000.0,
        timescale="5D",
        mean_velocity: tuple[float, float] = (0.0, 0.0),
        instruments: Iterable[Instrument] | None = None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            instruments = profile(sensors, depths)
        super().__init__(
            motion=RandomDrift(lon, lat, start=deploy, diffusivity=diffusivity,
                               timescale=timescale, mean_velocity=mean_velocity),
            schedule=Every(cycle, anchor=deploy),
            instruments=instruments,
            platform_id=platform_id,
        )


@register_platform("surface_drifter")
class SurfaceDrifter(Platform):
    """A surface drifter reporting near-surface measurements on a schedule.

    Parameters
    ----------
    lon, lat : float
        Deployment position, degrees.
    deploy : datetime-like, optional
        Deployment time.  Defaults to the start of the network window.
    every : timedelta-like
        Reporting interval.
    depth : float
        Measurement depth in metres.
    sensors : iterable of (str, float)
        ``(obs_type, error_std)`` pairs.
    diffusivity, timescale, mean_velocity
        Drift statistics; see :class:`~osselab.motion.drift.RandomDrift`.
    instruments : iterable of Instrument, optional
    platform_id : str, optional
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        deploy=None,
        every="1h",
        depth: float = NEAR_SURFACE_DEPTH,
        sensors: Iterable[tuple[str, float]] = DRIFTER_DEFAULT_SENSORS,
        diffusivity: float = 5000.0,
        timescale="2D",
        mean_velocity: tuple[float, float] = (0.0, 0.0),
        instruments: Iterable[Instrument] | None = None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            instruments = profile(sensors, [depth])
        super().__init__(
            motion=RandomDrift(lon, lat, start=deploy, diffusivity=diffusivity,
                               timescale=timescale, mean_velocity=mean_velocity),
            schedule=Every(every, anchor=deploy),
            instruments=instruments,
            platform_id=platform_id,
        )


@register_platform("glider")
class Glider(Platform):
    """An ocean glider: a slow sawtooth along waypoints.

    Each sample is taken at the glider's current depth, so successive
    observations step down and up through the water column.

    Parameters
    ----------
    waypoints : iterable of (lon, lat)
        Mission waypoints, degrees.
    speed : float
        Horizontal speed in m/s (about 0.25 for a buoyancy glider).
    depart : datetime-like, optional
        Mission start.  Defaults to the start of the network window.
    loop : bool
        Repeat the mission, returning to the first waypoint.
    max_depth, min_depth : float
        Depth range of each dive, metres.
    vertical_speed : float
        Dive and climb rate, m/s.
    every : timedelta-like
        Sampling interval along the path.
    sensors : iterable of (str, float)
        ``(obs_type, error_std)`` pairs, each recorded at the glider's depth.
    instruments : iterable of Instrument, optional
        Full control.  Use ``levels=None`` to record at the glider's depth.
    platform_id : str, optional
    """

    def __init__(
        self,
        waypoints: Iterable,
        speed: float = 0.25,
        depart=None,
        loop: bool = False,
        max_depth: float = 1000.0,
        min_depth: float = NEAR_SURFACE_DEPTH,
        vertical_speed: float = 0.15,
        every="10min",
        sensors: Iterable[tuple[str, float]] = GLIDER_DEFAULT_SENSORS,
        instruments: Iterable[Instrument] | None = None,
        platform_id: str | None = None,
    ):
        if instruments is None:
            instruments = [Instrument(t, "height (m)", None, err) for t, err in sensors]
        track = WaypointTrack(waypoints, speed, depart=depart, loop=loop)
        super().__init__(
            motion=Sawtooth(track, max_depth=max_depth, min_depth=min_depth,
                            vertical_speed=vertical_speed, start=depart),
            schedule=Every(every, anchor=depart),
            instruments=instruments,
            platform_id=platform_id,
        )


@register_platform("ship")
class Ship(Platform):
    """A ship on a waypoint track, with underway sensors and optional profiles.

    Underway sensors sample at ``underway_depth`` every ``underway_every``
    (a thermosalinograph).  If ``profile_every`` is set, the ship also takes
    a profile (XBT drops by default) on that schedule.  Nothing is sampled
    before departure or after arrival.

    Parameters
    ----------
    waypoints : iterable of (lon, lat)
        Cruise track, degrees.
    speed_knots : float
        Speed over ground in knots.
    depart : datetime-like, optional
        Departure time.  Defaults to the start of the network window.
    loop : bool
        Repeat the track, returning to the first waypoint.
    underway_every : timedelta-like or None
        Underway sampling interval; ``None`` for no underway sampling.
    underway_sensors : iterable of (str, float)
    underway_depth : float
        Intake depth in metres.
    profile_every : timedelta-like or None
        Profile interval; ``None`` (the default) for no profiles.
    profile_sensors : iterable of (str, float)
    profile_depths : iterable of float
    platform_id : str, optional
    """

    def __init__(
        self,
        waypoints: Iterable,
        speed_knots: float = 10.0,
        depart=None,
        loop: bool = False,
        underway_every="1h",
        underway_sensors: Iterable[tuple[str, float]] = SHIP_UNDERWAY_SENSORS,
        underway_depth: float = 5.0,
        profile_every=None,
        profile_sensors: Iterable[tuple[str, float]] = XBT_DEFAULT_SENSORS,
        profile_depths: Iterable[float] = XBT_DEPTHS,
        platform_id: str | None = None,
    ):
        if underway_every is None and profile_every is None:
            raise ValueError("a ship needs underway_every, profile_every, or both.")
        self.underway = None
        if underway_every is not None:
            self.underway = (Every(underway_every, anchor=depart),
                             tuple(profile(underway_sensors, [underway_depth])))
        self.profiles = None
        if profile_every is not None:
            self.profiles = (Every(profile_every, anchor=depart),
                             tuple(profile(profile_sensors, profile_depths)))
        main = self.underway or self.profiles
        super().__init__(
            motion=WaypointTrack(waypoints, speed_knots * KNOT, depart=depart, loop=loop),
            schedule=main[0],
            instruments=[i for part in (self.underway, self.profiles) if part for i in part[1]],
            platform_id=platform_id,
        )

    def observe(self, window: TimeWindow, trajectory: Trajectory):
        return self._finish(
            self.observe_with(window, trajectory, schedule, instruments)
            for schedule, instruments in (p for p in (self.underway, self.profiles) if p)
        )
