"""Longitude conventions, great circles and small displacements on the sphere."""

from __future__ import annotations

import numpy as np

#: Earth radius in metres (the value DART's threed_sphere locations use).
EARTH_RADIUS = 6371.0e3

#: Metres per second in one knot.
KNOT = 1852.0 / 3600.0


def wrap_lon_180(lon):
    """Wrap longitudes to ``[-180, 180)``.

    This is the range dartobsgen's bounding-box filter expects.
    """
    return (np.asarray(lon, dtype=float) + 180.0) % 360.0 - 180.0


def wrap_lon_360(lon):
    """Wrap longitudes to ``[0, 360)``, the range DART locations use."""
    return np.asarray(lon, dtype=float) % 360.0


def unwrap_lon(lon):
    """Remove 360-degree jumps from a sequence of longitudes.

    Use before interpolating along a path that crosses the dateline.
    """
    return np.rad2deg(np.unwrap(np.deg2rad(np.asarray(lon, dtype=float))))


def _to_xyz(lon, lat):
    lon_r, lat_r = np.deg2rad(lon), np.deg2rad(lat)
    c = np.cos(lat_r)
    return np.stack([c * np.cos(lon_r), c * np.sin(lon_r), np.sin(lat_r)], axis=-1)


def _from_xyz(xyz):
    x, y, z = xyz[..., 0], xyz[..., 1], xyz[..., 2]
    lon = np.rad2deg(np.arctan2(y, x))
    lat = np.rad2deg(np.arctan2(z, np.hypot(x, y)))
    return lon, lat


def gc_distance(lon1, lat1, lon2, lat2):
    """Great-circle distance in metres (haversine formula)."""
    lon1, lat1, lon2, lat2 = (np.deg2rad(np.asarray(a, dtype=float))
                              for a in (lon1, lat1, lon2, lat2))
    h = (np.sin((lat2 - lat1) / 2) ** 2
         + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2)
    return 2 * EARTH_RADIUS * np.arcsin(np.sqrt(np.clip(h, 0.0, 1.0)))


def gc_interpolate(lon1, lat1, lon2, lat2, frac):
    """Point a fraction *frac* of the way along the great circle from 1 to 2.

    All arguments broadcast.  Returns ``(lon, lat)`` with lon in
    ``[-180, 180]``.
    """
    p1, p2 = _to_xyz(lon1, lat1), _to_xyz(lon2, lat2)
    frac = np.asarray(frac, dtype=float)[..., None]
    omega = np.arccos(np.clip(np.sum(p1 * p2, axis=-1), -1.0, 1.0))[..., None]
    with np.errstate(invalid="ignore", divide="ignore"):
        so = np.sin(omega)
        w1 = np.where(so > 1e-12, np.sin((1 - frac) * omega) / so, 1 - frac)
        w2 = np.where(so > 1e-12, np.sin(frac * omega) / so, frac)
    return _from_xyz(w1 * p1 + w2 * p2)


def displace(lon, lat, dx, dy):
    """Move ``(lon, lat)`` by *dx* metres east and *dy* metres north.

    A local flat-earth step, accurate for displacements much smaller than
    the Earth's radius.  Latitude is clipped to ±89.9 degrees.
    """
    lat = np.asarray(lat, dtype=float)
    new_lat = np.clip(lat + np.rad2deg(np.asarray(dy) / EARTH_RADIUS), -89.9, 89.9)
    coslat = np.cos(np.deg2rad(lat))
    new_lon = np.asarray(lon, dtype=float) + np.rad2deg(np.asarray(dx) / (EARTH_RADIUS * coslat))
    return new_lon, new_lat
