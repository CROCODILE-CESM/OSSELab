"""Vertical sawtooth on top of any horizontal motion: a glider."""

from __future__ import annotations

import numpy as np

from ..core.window import TimeWindow, to_timestamp
from .base import Motion, Trajectory, as_ns


class Sawtooth(Motion):
    """Dive and climb between two depths while moving horizontally.

    Depth is a triangle wave: down from ``min_depth`` to ``max_depth`` at
    ``vertical_speed``, then back up, repeating.  The horizontal path, and
    when the platform is active, come from ``horizontal``.

    Parameters
    ----------
    horizontal : Motion
        The horizontal motion, e.g. a slow
        :class:`~osselab.motion.waypoint.WaypointTrack`.
    max_depth : float
        Deepest point of each dive, metres (positive down).
    min_depth : float
        Shallowest point, metres.
    vertical_speed : float
        Dive and climb rate in m/s.
    start : datetime-like, optional
        When the first dive starts at ``min_depth``.  Defaults to the start
        of the network window.
    """

    def __init__(self, horizontal: Motion, max_depth: float, min_depth: float = 0.0,
                 vertical_speed: float = 0.15, start=None):
        if not isinstance(horizontal, Motion):
            raise TypeError("horizontal must be a Motion.")
        if not 0 <= min_depth < max_depth:
            raise ValueError(f"need 0 <= min_depth < max_depth; got {min_depth}, {max_depth}.")
        if not vertical_speed > 0:
            raise ValueError(f"vertical_speed must be positive; got {vertical_speed}.")
        self.horizontal = horizontal
        self.max_depth = float(max_depth)
        self.min_depth = float(min_depth)
        self.vertical_speed = float(vertical_speed)
        self.start = None if start is None else to_timestamp(start)

    @property
    def period_seconds(self) -> float:
        """Time for one dive and climb."""
        return 2.0 * (self.max_depth - self.min_depth) / self.vertical_speed

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> _SawtoothTrajectory:
        start = window.start if self.start is None else self.start
        return _SawtoothTrajectory(self, self.horizontal.realize(window, rng), start)

    def __repr__(self) -> str:
        return (f"Sawtooth({self.horizontal!r}, max_depth={self.max_depth}, "
                f"min_depth={self.min_depth}, vertical_speed={self.vertical_speed})")


class _SawtoothTrajectory(Trajectory):
    def __init__(self, saw: Sawtooth, horizontal: Trajectory, start):
        self.saw = saw
        self.horizontal = horizontal
        self.start_ns = as_ns(np.datetime64(start.to_datetime64(), "ns"))

    def positions(self, times):
        return self.horizontal.positions(times)

    def vertical(self, times):
        s = self.saw
        elapsed = np.maximum((as_ns(times) - self.start_ns) / 1e9, 0.0)
        period = s.period_seconds
        phase = np.mod(elapsed, period)
        half = period / 2.0
        travelled = np.where(phase < half, phase, period - phase) * s.vertical_speed
        return s.min_depth + travelled

    def phase(self, times):
        s = self.saw
        elapsed = np.maximum((as_ns(times) - self.start_ns) / 1e9, 0.0)
        going_down = np.mod(elapsed, s.period_seconds) < s.period_seconds / 2.0
        return np.where(going_down, "descending", "ascending").astype(object)

    def active(self, times):
        return self.horizontal.active(times)
