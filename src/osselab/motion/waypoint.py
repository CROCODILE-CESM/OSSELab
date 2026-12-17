"""Constant-speed travel along great circles between waypoints."""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np

from ..core.geo import gc_distance, gc_interpolate
from ..core.window import TimeWindow, to_timestamp
from .base import Motion, Trajectory, as_ns


class WaypointTrack(Motion):
    """Travel from waypoint to waypoint along great circles at constant speed.

    Before departure the platform waits at the first waypoint, inactive.
    After arriving at the last waypoint it stays there, inactive, unless
    ``loop`` is set.

    Parameters
    ----------
    waypoints : iterable of (lon, lat)
        At least two points, in degrees.
    speed : float
        Speed over ground in m/s (1 knot is ``osselab.core.geo.KNOT`` m/s).
    depart : datetime-like, optional
        Departure time.  Defaults to the start of the network window.
    loop : bool
        Return to the first waypoint and repeat the track indefinitely.
    """

    def __init__(self, waypoints: Iterable, speed: float, depart=None, loop: bool = False):
        pts = np.asarray(list(waypoints), dtype=float)
        if pts.ndim != 2 or pts.shape[1] != 2 or len(pts) < 2:
            raise ValueError("waypoints must be at least two (lon, lat) pairs.")
        if np.any(np.abs(pts[:, 1]) > 90):
            raise ValueError("waypoint latitudes must be within [-90, 90].")
        if not speed > 0:
            raise ValueError(f"speed must be positive; got {speed}.")
        if loop:
            pts = np.vstack([pts, pts[:1]])
        self.waypoints = pts
        self.speed = float(speed)
        self.depart = None if depart is None else to_timestamp(depart)
        self.loop = loop
        legs = gc_distance(pts[:-1, 0], pts[:-1, 1], pts[1:, 0], pts[1:, 1])
        self.leg_seconds = legs / self.speed
        self.cum_seconds = np.concatenate([[0.0], np.cumsum(self.leg_seconds)])

    @property
    def duration_seconds(self) -> float:
        """Time to sail the whole track once."""
        return float(self.cum_seconds[-1])

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> _WaypointTrajectory:
        depart = window.start if self.depart is None else self.depart
        return _WaypointTrajectory(self, depart)

    def __repr__(self) -> str:
        return (f"WaypointTrack({len(self.waypoints)} waypoints, speed={self.speed} m/s, "
                f"depart={self.depart}, loop={self.loop})")


class _WaypointTrajectory(Trajectory):
    def __init__(self, track: WaypointTrack, depart):
        self.track = track
        self.depart_ns = as_ns(np.datetime64(depart.to_datetime64(), "ns"))

    def _elapsed(self, times) -> np.ndarray:
        return (as_ns(times) - self.depart_ns) / 1e9

    def positions(self, times):
        tr = self.track
        elapsed = self._elapsed(times)
        total = tr.duration_seconds
        if tr.loop and total > 0:
            elapsed = np.where(elapsed > 0, np.mod(elapsed, total), elapsed)
        elapsed = np.clip(elapsed, 0.0, total)
        leg = np.clip(np.searchsorted(tr.cum_seconds, elapsed, side="right") - 1,
                      0, len(tr.leg_seconds) - 1)
        with np.errstate(invalid="ignore", divide="ignore"):
            frac = np.where(tr.leg_seconds[leg] > 0,
                            (elapsed - tr.cum_seconds[leg]) / tr.leg_seconds[leg], 0.0)
        p = tr.waypoints
        return gc_interpolate(p[leg, 0], p[leg, 1], p[leg + 1, 0], p[leg + 1, 1], frac)

    def active(self, times):
        elapsed = self._elapsed(times)
        if self.track.loop:
            return elapsed >= 0
        return (elapsed >= 0) & (elapsed <= self.track.duration_seconds)
