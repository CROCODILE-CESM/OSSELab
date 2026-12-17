"""Ocean observing platforms."""

from __future__ import annotations

from collections.abc import Iterable

from ..instruments import Instrument, profile
from ..motion.stationary import Stationary
from ..schedule import Every
from .base import Platform, register_platform

#: Default mooring sensors: ``(obs_type, error_std)``.  The salinity error is
#: in kg/kg (0.1 psu), matching dartobsgen's MOM6 example, where DART's MOM6
#: interface converts the model's psu.  Check the units your model expects.
MOORING_DEFAULT_SENSORS: tuple[tuple[str, float], ...] = (
    ("MOORING_TEMPERATURE", 0.2),
    ("MOORING_SALINITY", 1.0e-4),
)


@register_platform("mooring")
class Mooring(Platform):
    """A fixed mooring sampling a set of depths at a regular interval.

    Parameters
    ----------
    lon, lat : float
        Position in degrees.
    depths : iterable of float
        Sensor depths in metres (positive down), written with
        ``vert_unit="height (m)"``.
    every : timedelta-like
        Sampling interval, e.g. ``"1h"``.  Samples line up with ``anchor``,
        or with the start of the network window when ``anchor`` is None.
    sensors : iterable of (str, float), optional
        ``(obs_type, error_std)`` pairs, each measured at every depth.
        Defaults to :data:`MOORING_DEFAULT_SENSORS` (temperature and
        salinity).  Ignored when ``instruments`` is given.
    instruments : iterable of Instrument, optional
        Full control: use these instruments instead of ``depths`` and
        ``sensors``.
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
