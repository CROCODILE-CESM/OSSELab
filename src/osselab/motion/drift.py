"""Random drift: floats and drifters carried by an unknown current."""

from __future__ import annotations

import math

import numpy as np

from ..core.geo import EARTH_RADIUS, unwrap_lon
from ..core.window import TimeWindow, to_timedelta, to_timestamp
from .base import Motion, Trajectory, as_ns


class RandomDrift(Motion):
    """Drift with a random velocity that changes smoothly over time.

    Each velocity component is a mean plus an Ornstein–Uhlenbeck process:
    random, but correlated over ``timescale``.  Over times much longer than
    ``timescale`` the spread grows like a random walk with the given
    ``diffusivity``; over shorter times the track is smooth, which looks
    like a real drifter in an animation.

    The path is drawn once per network, on a ``dt`` grid, and interpolated
    linearly in between.  It does not know about land or the model's
    currents; use a mask when deploying to keep platforms in the ocean.

    Parameters
    ----------
    lon, lat : float
        Deployment position in degrees.
    start : datetime-like, optional
        Deployment time; the platform is inactive before it.  Defaults to
        the start of the network window.
    diffusivity : float
        Eddy diffusivity in m²/s.  Roughly 1e3 for an Argo float at its
        parking depth, a few times 1e3 for a surface drifter.
    timescale : timedelta-like
        How long the random velocity stays correlated (Lagrangian
        timescale), e.g. ``"2D"``.
    mean_velocity : (float, float)
        Steady eastward and northward velocity in m/s.
    dt : timedelta-like
        Step of the internal grid.
    """

    def __init__(
        self,
        lon: float,
        lat: float,
        start=None,
        diffusivity: float = 1000.0,
        timescale="2D",
        mean_velocity: tuple[float, float] = (0.0, 0.0),
        dt="1h",
    ):
        if not -90.0 <= lat <= 90.0:
            raise ValueError(f"latitude must be within [-90, 90]; got {lat}.")
        if diffusivity < 0:
            raise ValueError(f"diffusivity must be non-negative; got {diffusivity}.")
        self.lon = float(lon)
        self.lat = float(lat)
        self.start = None if start is None else to_timestamp(start)
        self.diffusivity = float(diffusivity)
        self.timescale = to_timedelta(timescale)
        self.dt = to_timedelta(dt)
        if self.timescale.total_seconds() <= 0 or self.dt.total_seconds() <= 0:
            raise ValueError("timescale and dt must be positive.")
        self.mean_velocity = (float(mean_velocity[0]), float(mean_velocity[1]))

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> _GridTrajectory:
        start = window.start if self.start is None else self.start
        dt = self.dt.total_seconds()
        span = max((window.end - start).total_seconds(), 0.0)
        n = math.ceil(span / dt) + 1
        t_ns = as_ns(np.datetime64(start.to_datetime64(), "ns")) + (
            np.arange(n, dtype=np.int64) * int(self.dt.value)
        )

        tl = self.timescale.total_seconds()
        a = math.exp(-dt / tl)
        sigma = math.sqrt(self.diffusivity / tl)  # velocity std, m/s
        b = sigma * math.sqrt(1.0 - a * a)
        noise = rng.standard_normal((2, n))
        u = np.empty(n)
        v = np.empty(n)
        u[0], v[0] = sigma * noise[0, 0], sigma * noise[1, 0]
        for i in range(1, n):
            u[i] = a * u[i - 1] + b * noise[0, i]
            v[i] = a * v[i - 1] + b * noise[1, i]
        u += self.mean_velocity[0]
        v += self.mean_velocity[1]

        # Integrate: step i moves from point i to i+1 with velocity i.
        dlat = np.rad2deg(v[:-1] * dt / EARTH_RADIUS)
        lat = np.concatenate([[self.lat], self.lat + np.cumsum(dlat)])
        lat = np.clip(lat, -89.9, 89.9)
        coslat = np.cos(np.deg2rad(lat[:-1]))
        dlon = np.rad2deg(u[:-1] * dt / (EARTH_RADIUS * coslat))
        lon = np.concatenate([[self.lon], self.lon + np.cumsum(dlon)])
        return _GridTrajectory(t_ns, lon, lat, start_ns=t_ns[0])

    def __repr__(self) -> str:
        return (f"RandomDrift(lon={self.lon}, lat={self.lat}, start={self.start}, "
                f"diffusivity={self.diffusivity}, timescale={str(self.timescale)!r})")


class _GridTrajectory(Trajectory):
    """A path known at grid times, linearly interpolated in between.

    Longitudes are stored unwrapped so interpolation across the dateline is
    correct.  Before the first and after the last grid time the platform
    stays at the end points.  Active from ``start_ns`` to ``end_ns``.
    """

    def __init__(self, t_ns, lon, lat, vertical=None, start_ns=None, end_ns=None):
        self.t_ns = np.asarray(t_ns, dtype=np.int64)
        self.lon = unwrap_lon(lon)
        self.lat = np.asarray(lat, dtype=float)
        self.vert = None if vertical is None else np.asarray(vertical, dtype=float)
        self.start_ns = self.t_ns[0] if start_ns is None else start_ns
        self.end_ns = end_ns

    def positions(self, times):
        t = as_ns(times)
        return np.interp(t, self.t_ns, self.lon), np.interp(t, self.t_ns, self.lat)

    def vertical(self, times):
        if self.vert is None:
            return None
        return np.interp(as_ns(times), self.t_ns, self.vert)

    def active(self, times):
        t = as_ns(times)
        ok = t >= self.start_ns
        if self.end_ns is not None:
            ok &= t <= self.end_ns
        return ok
