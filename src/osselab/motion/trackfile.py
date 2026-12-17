"""A path given as a table of times and positions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.window import TimeWindow
from .base import Motion, as_ns
from .drift import _GridTrajectory


class TrackFile(Motion):
    """Follow a path read from a CSV file or a DataFrame.

    Positions are interpolated linearly in time between rows (across the
    dateline correctly).  The platform is active from the first row's time
    to the last.  Use it for a real cruise plan, an AUV mission, or any
    path made elsewhere.

    Parameters
    ----------
    source : str, path-like or pandas.DataFrame
        A CSV file (with a header row) or a DataFrame.
    time, lon, lat : str
        Column names.  Times may be any format pandas parses.
    vertical : str, optional
        Column with the platform's vertical position (for instruments
        created with ``levels=None``).
    """

    def __init__(self, source, time: str = "time", lon: str = "lon", lat: str = "lat",
                 vertical: str | None = None):
        df = source.copy() if isinstance(source, pd.DataFrame) else pd.read_csv(source)
        needed = [time, lon, lat] + ([vertical] if vertical else [])
        missing = [c for c in needed if c not in df.columns]
        if missing:
            raise ValueError(f"track is missing column(s) {missing}; it has {list(df.columns)}.")
        if len(df) < 1:
            raise ValueError("track has no rows.")
        # utc=True also accepts timezone-aware times; DART times are naive UTC.
        df[time] = pd.to_datetime(df[time], utc=True).dt.tz_localize(None)
        df = df.sort_values(time, kind="mergesort")
        if df[time].duplicated().any():
            raise ValueError("track has repeated times.")
        lat_vals = df[lat].to_numpy(dtype=float)
        if np.any(np.abs(lat_vals) > 90):
            raise ValueError("track latitudes must be within [-90, 90].")
        self.t_ns = as_ns(df[time].to_numpy())
        self.lon = df[lon].to_numpy(dtype=float)
        self.lat = lat_vals
        self.vert = df[vertical].to_numpy(dtype=float) if vertical else None

    def realize(self, window: TimeWindow, rng: np.random.Generator) -> _GridTrajectory:
        return _GridTrajectory(self.t_ns, self.lon, self.lat, vertical=self.vert,
                               start_ns=self.t_ns[0], end_ns=self.t_ns[-1])

    def __repr__(self) -> str:
        return f"TrackFile({len(self.t_ns)} points)"
