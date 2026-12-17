"""A platform that stays in one place."""

from __future__ import annotations

import numpy as np

from ..core.window import TimeWindow
from .base import Motion, Trajectory


class Stationary(Motion, Trajectory):
    """Fixed at ``(lon, lat)``: a mooring, a weather station, a sonde site.

    Being deterministic, it is its own trajectory.

    Parameters
    ----------
    lon, lat : float
        Position in degrees.
    """

    def __init__(self, lon: float, lat: float):
        if not -90.0 <= lat <= 90.0:
            raise ValueError(f"latitude must be within [-90, 90]; got {lat}.")
        self.lon = float(lon)
        self.lat = float(lat)

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> Stationary:
        return self

    def positions(self, times: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        n = len(times)
        return np.full(n, self.lon), np.full(n, self.lat)

    def __repr__(self) -> str:
        return f"Stationary(lon={self.lon}, lat={self.lat})"
