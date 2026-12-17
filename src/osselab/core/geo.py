"""Longitude conventions and other small geographic helpers."""

from __future__ import annotations

import numpy as np


def wrap_lon_180(lon):
    """Wrap longitudes to ``[-180, 180)``.

    This is the range dartobsgen's bounding-box filter expects.
    """
    return (np.asarray(lon, dtype=float) + 180.0) % 360.0 - 180.0


def wrap_lon_360(lon):
    """Wrap longitudes to ``[0, 360)``, the range DART locations use."""
    return np.asarray(lon, dtype=float) % 360.0
