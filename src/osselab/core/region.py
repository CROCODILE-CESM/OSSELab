"""Geographic regions a network is clipped to."""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class Region(ABC):
    """A geographic area.  Subclass and implement :meth:`contains`.

    Regions combine with ``&``: ``box & ocean`` contains the points in both.
    """

    @abstractmethod
    def contains(self, lon, lat) -> np.ndarray:
        """Boolean mask: which ``(lon, lat)`` points are inside the region.

        Longitudes may use any convention (-180–180, 0–360, ...).
        """

    def __and__(self, other: Region) -> Region:
        if not isinstance(other, Region):
            return NotImplemented
        return Intersection(self, other)


class Intersection(Region):
    """Points inside every one of several regions."""

    def __init__(self, *regions: Region):
        self.regions = regions

    def contains(self, lon, lat) -> np.ndarray:
        inside = np.ones(np.shape(lon), dtype=bool)
        for r in self.regions:
            inside &= r.contains(lon, lat)
        return inside

    def __repr__(self) -> str:
        return " & ".join(repr(r) for r in self.regions)


def _xyz(lon, lat) -> np.ndarray:
    lon_r, lat_r = np.deg2rad(lon), np.deg2rad(lat)
    c = np.cos(lat_r)
    return np.stack([c * np.cos(lon_r), c * np.sin(lon_r), np.sin(lat_r)], axis=-1)


class GridMask(Region):
    """The wet (or any masked) cells of a model grid, by nearest cell centre.

    A point is inside when the nearest grid cell centre is unmasked and is
    no farther away than the grid's largest cell spacing, so points beyond
    the edge of a regional grid are outside.  Works for curvilinear grids.
    Uses ``scipy.spatial.cKDTree`` when scipy is installed, and a slower
    search otherwise.

    Parameters
    ----------
    lon, lat : array-like, 2-D
        Cell-centre longitudes and latitudes, degrees.
    mask : array-like, 2-D
        Nonzero (or True) where a point counts as inside, e.g. MOM6's
        ``wet``.
    """

    def __init__(self, lon, lat, mask):
        lon, lat, mask = (np.asarray(a) for a in (lon, lat, mask))
        if lon.ndim != 2 or lon.shape != lat.shape or lon.shape != mask.shape:
            raise ValueError("lon, lat and mask must be 2-D arrays of the same shape.")
        xyz = _xyz(lon.astype(float), lat.astype(float))
        steps = [np.linalg.norm(np.diff(xyz, axis=ax), axis=-1) for ax in (0, 1)]
        steps = np.concatenate([s.ravel() for s in steps if s.size])
        if steps.size == 0:
            raise ValueError("the grid needs at least two cells.")
        self._max_chord = float(steps.max())
        # Kept for plotting (osselab.viz draws the masked-out cells as land).
        self.lon, self.lat = lon.astype(float), lat.astype(float)
        self.mask = mask.astype(bool)
        self._xyz = xyz.reshape(-1, 3)
        self._wet = mask.ravel().astype(bool)
        self.shape = lon.shape
        try:
            from scipy.spatial import cKDTree
        except ImportError:  # pragma: no cover - exercised only without scipy
            self._tree = None
        else:
            self._tree = cKDTree(self._xyz)

    @classmethod
    def from_netcdf(cls, path, mask_var: str = "wet", lon_var: str = "geolon",
                    lat_var: str = "geolat") -> GridMask:
        """Read a mask from a netCDF file (MOM6 ``static`` file names by default).

        Needs xarray.
        """
        import xarray as xr

        with xr.open_dataset(path, decode_times=False) as ds:
            return cls(ds[lon_var].values, ds[lat_var].values, ds[mask_var].values)

    def _nearest(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        if self._tree is not None:
            dist, idx = self._tree.query(pts)
            return np.asarray(dist), np.asarray(idx)
        idx = np.empty(len(pts), dtype=np.int64)
        for s in range(0, len(pts), 1000):
            idx[s:s + 1000] = np.argmax(pts[s:s + 1000] @ self._xyz.T, axis=1)
        dist = np.linalg.norm(pts - self._xyz[idx], axis=1)
        return dist, idx

    def contains(self, lon, lat) -> np.ndarray:
        lon = np.asarray(lon, dtype=float)
        lat = np.asarray(lat, dtype=float)
        shape = np.broadcast(lon, lat).shape
        pts = _xyz(*np.broadcast_arrays(lon, lat)).reshape(-1, 3)
        if len(pts) == 0:
            return np.zeros(shape, dtype=bool)
        dist, idx = self._nearest(pts)
        inside = self._wet[idx] & (dist <= self._max_chord)
        return inside.reshape(shape)

    def __repr__(self) -> str:
        return f"GridMask({self.shape[0]}x{self.shape[1]}, {int(self._wet.sum())} inside)"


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

    @property
    def width(self) -> float:
        """Eastward width in degrees, from ``lon_min``; 360 for every longitude."""
        return self._width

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
