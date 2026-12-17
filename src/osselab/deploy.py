"""Deploy many platforms at once: random, on a grid, or at given positions.

Each helper takes a platform class (or any callable) that accepts ``lon``,
``lat`` and ``platform_id`` keywords, such as
:class:`~osselab.platforms.ocean.ArgoFloat` or
:class:`~osselab.platforms.ocean.Mooring`, and returns a list of platforms.
Extra keywords are passed to every platform::

    floats = deploy.random_in_region(ArgoFloat, region, 50, seed=1, cycle="5D")

``accept`` filters candidate positions, typically to keep platforms in the
ocean.  It is called as ``accept(lon, lat)`` with arrays and returns a
boolean mask, e.g. with a dartobsgen land-sea polygon::

    import shapely
    from dartobsgen import polygon_from_netcdf_mask
    ocean = polygon_from_netcdf_mask("ocean_static.nc", "wet", "geolat", "geolon")
    accept = lambda lon, lat: shapely.contains_xy(ocean, lon, lat)
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

import numpy as np

from .core.geo import wrap_lon_180
from .core.region import BoundingBox
from .platforms.base import Platform

Accept = Callable[[np.ndarray, np.ndarray], np.ndarray]


def _prefix(platform, id_prefix):
    if id_prefix is not None:
        return id_prefix
    return getattr(platform, "platform_type", None) or getattr(platform, "__name__", "platform")


def at_positions(platform, positions: Iterable, id_prefix: str | None = None,
                 **kwargs) -> list[Platform]:
    """One platform at each ``(lon, lat)`` in *positions*.

    Platforms are given ids ``"<id_prefix>-<n>"``; the prefix defaults to
    the class's ``platform_type``.
    """
    prefix = _prefix(platform, id_prefix)
    return [
        platform(lon=float(lon), lat=float(lat), platform_id=f"{prefix}-{i}", **kwargs)
        for i, (lon, lat) in enumerate(positions)
    ]


def random_in_region(platform, region: BoundingBox, n: int, seed: int = 0,
                     accept: Accept | None = None, id_prefix: str | None = None,
                     max_tries: int = 100, **kwargs) -> list[Platform]:
    """*n* platforms at random positions, uniform by area, inside *region*.

    Positions come from their own generator seeded with *seed*, separate
    from the network's seed, so the deployment can be held fixed while the
    network's drift changes, or the other way round.

    Raises
    ------
    RuntimeError
        If ``accept`` rejects so many candidates that *n* positions are not
        found within ``max_tries`` rounds.
    """
    if not isinstance(region, BoundingBox):
        raise TypeError("random_in_region needs a BoundingBox region.")
    if n < 0:
        raise ValueError(f"n must be non-negative; got {n}.")
    rng = np.random.default_rng(seed)
    s0, s1 = np.sin(np.deg2rad([region.lat_min, region.lat_max]))
    lons: list[float] = []
    lats: list[float] = []
    for _ in range(max_tries):
        if len(lons) >= n:
            break
        m = max(2 * (n - len(lons)), 16)
        lon = wrap_lon_180(region.lon_min + rng.uniform(0.0, region.width, m))
        lat = np.rad2deg(np.arcsin(rng.uniform(s0, s1, m)))  # uniform by area
        ok = np.ones(m, dtype=bool) if accept is None else np.asarray(accept(lon, lat), bool)
        lons.extend(lon[ok])
        lats.extend(lat[ok])
    if len(lons) < n:
        raise RuntimeError(
            f"found only {len(lons)} of {n} accepted positions in {region}; "
            "is the accept mask almost empty there?"
        )
    return at_positions(platform, zip(lons[:n], lats[:n]), id_prefix=id_prefix, **kwargs)


def regular_grid(platform, region: BoundingBox, dlon: float, dlat: float,
                 accept: Accept | None = None, id_prefix: str | None = None,
                 **kwargs) -> list[Platform]:
    """Platforms on a regular lon/lat grid inside *region*.

    Grid points sit at the centres of ``dlon`` by ``dlat`` cells covering
    the region, so none lies on its edge.
    """
    if not isinstance(region, BoundingBox):
        raise TypeError("regular_grid needs a BoundingBox region.")
    if not (dlon > 0 and dlat > 0):
        raise ValueError("dlon and dlat must be positive.")
    n_lon = max(int(np.floor(region.width / dlon)), 1)
    n_lat = max(int(np.floor((region.lat_max - region.lat_min) / dlat)), 1)
    lon_1d = wrap_lon_180(region.lon_min + (np.arange(n_lon) + 0.5) * dlon)
    lat_1d = region.lat_min + (np.arange(n_lat) + 0.5) * dlat
    lat, lon = np.meshgrid(lat_1d, lon_1d, indexing="ij")
    lon, lat = lon.ravel(), lat.ravel()
    if accept is not None:
        ok = np.asarray(accept(lon, lat), bool)
        lon, lat = lon[ok], lat[ok]
    return at_positions(platform, zip(lon, lat), id_prefix=id_prefix, **kwargs)
