"""Radiosonde balloons: launched from a site, rising and drifting with the wind."""

from __future__ import annotations

import numpy as np

from ..core.geo import displace
from ..core.window import TimeWindow
from ..schedule import Schedule
from .base import Motion, Trajectory, as_ns

# ICAO standard atmosphere constants.
_G = 9.80665
_R = 287.053
_P0, _T0, _LAPSE = 101325.0, 288.15, 0.0065
_P11, _T11 = 22632.06, 216.65
_P20 = 5474.89


def standard_height(pressure_pa):
    """Height in metres of a pressure in Pa in the ICAO standard atmosphere.

    Covers the troposphere, the isothermal layer to 20 km, and the layer
    above to about 32 km (10 hPa).  Good enough to time a balloon's ascent.
    """
    p = np.asarray(pressure_pa, dtype=float)
    if np.any(p <= 0):
        raise ValueError("pressures must be positive.")
    tropo = _T0 / _LAPSE * (1.0 - (p / _P0) ** (_R * _LAPSE / _G))
    iso = 11000.0 + _R * _T11 / _G * np.log(_P11 / p)
    upper = 20000.0 + _T11 / 0.001 * ((p / _P20) ** (-_R * 0.001 / _G) - 1.0)
    return np.where(p >= _P11, tropo, np.where(p >= _P20, iso, upper))


def standard_pressure(height_m):
    """Pressure in Pa at a height in metres; the inverse of :func:`standard_height`."""
    z = np.asarray(height_m, dtype=float)
    tropo = _P0 * (1.0 - _LAPSE * z / _T0) ** (_G / (_R * _LAPSE))
    iso = _P11 * np.exp(-_G * (z - 11000.0) / (_R * _T11))
    upper = _P20 * (1.0 + 0.001 * (z - 20000.0) / _T11) ** (-_G / (_R * 0.001))
    return np.where(z <= 11000.0, tropo, np.where(z <= 20000.0, iso, upper))


class BalloonAscent(Motion):
    """Balloons launched from a fixed site on a schedule.

    Each balloon rises at ``ascent_rate`` until it reaches
    ``burst_pressure``, drifting with a wind drawn at random for that
    launch and held constant through the flight.  Between flights the
    platform is at the launch site.

    Parameters
    ----------
    lon, lat : float
        Launch site, degrees.
    launches : Schedule
        Launch times, e.g. ``AtTimes(["00:00", "12:00"])``.
    ascent_rate : float
        Rise rate in m/s (about 5 for a radiosonde).
    burst_pressure : float
        Pressure in Pa where the balloon bursts and reporting stops.
    wind_mean : (float, float)
        Mean eastward and northward drift wind, m/s.
    wind_std : float
        Standard deviation of each wind component, m/s.  Zero gives
        vertical ascents.
    """

    def __init__(self, lon: float, lat: float, launches: Schedule, ascent_rate: float = 5.0,
                 burst_pressure: float = 1000.0, wind_mean=(0.0, 0.0), wind_std: float = 10.0):
        if not -90.0 <= lat <= 90.0:
            raise ValueError(f"latitude must be within [-90, 90]; got {lat}.")
        if not isinstance(launches, Schedule):
            raise TypeError("launches must be a Schedule.")
        if not ascent_rate > 0:
            raise ValueError(f"ascent_rate must be positive; got {ascent_rate}.")
        if not 0 < burst_pressure < _P0:
            raise ValueError(f"burst_pressure must be in (0, {_P0}) Pa; got {burst_pressure}.")
        if wind_std < 0:
            raise ValueError("wind_std must be non-negative.")
        self.lon, self.lat = float(lon), float(lat)
        self.launches = launches
        self.ascent_rate = float(ascent_rate)
        self.burst_pressure = float(burst_pressure)
        self.wind_mean = (float(wind_mean[0]), float(wind_mean[1]))
        self.wind_std = float(wind_std)

    @property
    def flight_seconds(self) -> float:
        return float(standard_height(self.burst_pressure)) / self.ascent_rate

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> BalloonTrajectory:
        launch_ns = as_ns(self.launches.times(window))
        winds = np.asarray(self.wind_mean) + self.wind_std * rng.standard_normal((len(launch_ns), 2))
        return BalloonTrajectory(self, launch_ns, winds)

    def __repr__(self) -> str:
        return (f"BalloonAscent(lon={self.lon}, lat={self.lat}, launches={self.launches!r}, "
                f"ascent_rate={self.ascent_rate})")


class BalloonTrajectory(Trajectory):
    """Every flight of a :class:`BalloonAscent` over one window."""

    def __init__(self, balloon: BalloonAscent, launch_ns: np.ndarray, winds: np.ndarray):
        self.balloon = balloon
        self.launch_ns = launch_ns
        self.winds = winds  # (n_launches, 2) m/s

    def _flight(self, times):
        """Flight index, seconds since launch, and whether aloft (needs >= 1 launch)."""
        t = as_ns(times)
        k = np.searchsorted(self.launch_ns, t, side="right") - 1
        has = k >= 0
        kk = np.where(has, k, 0)
        elapsed = np.where(has, (t - self.launch_ns[kk]) / 1e9, 0.0)
        aloft = has & (elapsed <= self.balloon.flight_seconds)
        return kk, np.where(aloft, elapsed, 0.0), aloft

    def positions(self, times):
        b = self.balloon
        if len(self.launch_ns) == 0:
            n = len(times)
            return np.full(n, b.lon), np.full(n, b.lat)
        k, elapsed, _ = self._flight(times)
        return displace(b.lon, b.lat, self.winds[k, 0] * elapsed, self.winds[k, 1] * elapsed)

    def vertical(self, times):
        """Pressure (Pa) of the balloon, or surface pressure between flights."""
        if len(self.launch_ns) == 0:
            return np.full(len(times), _P0)
        _, elapsed, _ = self._flight(times)
        return standard_pressure(elapsed * self.balloon.ascent_rate)

    def phase(self, times):
        if len(self.launch_ns) == 0:
            return np.full(len(times), "ground", dtype=object)
        _, _, aloft = self._flight(times)
        return np.where(aloft, "aloft", "ground").astype(object)

    def level_crossings(self, pressures):
        """When and where each flight passes each pressure level.

        Levels above the burst pressure are never reached and are skipped.

        Returns
        -------
        times : numpy.ndarray of datetime64[ns]
        lon, lat, pressure : numpy.ndarray
            One entry per flight per level reached, ordered by flight and
            then by level as given.
        """
        b = self.balloon
        p = np.asarray(pressures, dtype=float)
        p = p[p >= b.burst_pressure]
        # Seconds after launch, rounded to whole seconds as DART stores times.
        elapsed = np.round(standard_height(p) / b.ascent_rate)
        n_l, n_p = len(self.launch_ns), len(p)
        t_ns = (self.launch_ns[:, None] + (elapsed[None, :] * 1e9).astype(np.int64)).ravel()
        e = np.tile(elapsed, n_l)
        k = np.repeat(np.arange(n_l), n_p)
        lon, lat = displace(b.lon, b.lat, self.winds[k, 0] * e, self.winds[k, 1] * e)
        return t_ns.astype("datetime64[ns]"), lon, lat, np.tile(p, n_l)
