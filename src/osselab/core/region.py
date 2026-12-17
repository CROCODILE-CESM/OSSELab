"""Geographic regions a network is clipped to."""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class Region(ABC):
    """A geographic area.  Subclass and implement :meth:`contains`."""

    @abstractmethod
    def contains(self, lon, lat) -> np.ndarray:
        """Boolean mask: which ``(lon, lat)`` points are inside the region.

        Longitudes may use any convention (-180–180, 0–360, ...).
        """


class BoundingBox(Region):
    """A longitude/latitude box.

    The box runs **eastward** from ``lon_min`` to ``lon_max``, so a box that
    crosses the dateline is written naturally: ``lon_min=170, lon_max=-170``
    is a 20-degree box centred on 180.  Longitudes may be given in either
    -180–180 or 0–360.  A span of 360 degrees or more covers every longitude.

    Parameters
    ----------
    lon_min, lon_max : float
        Western and eastern edges, in degrees.
    lat_min, lat_max : float
        Southern and northern edges, in degrees (-90 to 90).
    """

    def __init__(self, lon_min: float, lon_max: float, lat_min: float, lat_max: float):
        if not -90.0 <= lat_min <= lat_max <= 90.0:
            raise ValueError(
                f"need -90 <= lat_min <= lat_max <= 90; got lat_min={lat_min}, "
                f"lat_max={lat_max}."
            )
        self.lon_min = float(lon_min)
        self.lon_max = float(lon_max)
        self.lat_min = float(lat_min)
        self.lat_max = float(lat_max)
        span = self.lon_max - self.lon_min
        # Eastward width in [0, 360]; 360 means every longitude.
        self._width = 360.0 if span >= 360.0 else span % 360.0

    def contains(self, lon, lat) -> np.ndarray:
        lon = np.asarray(lon, dtype=float)
        lat = np.asarray(lat, dtype=float)
        in_lon = (lon - self.lon_min) % 360.0 <= self._width
        in_lat = (lat >= self.lat_min) & (lat <= self.lat_max)
        return np.asarray(in_lon & in_lat)

    def __repr__(self) -> str:
        return (
            f"BoundingBox(lon_min={self.lon_min}, lon_max={self.lon_max}, "
            f"lat_min={self.lat_min}, lat_max={self.lat_max})"
        )
