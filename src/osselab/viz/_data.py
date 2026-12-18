"""Turning plot inputs into observation and track tables.

Every plot accepts a *source*: a network (anything with ``generate()``), an
observation table, or the path of a saved table or obs_seq file.  Plots
read only tables, never platform classes, so a new platform needs nothing
here.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..core.geo import wrap_lon_180
from ..core.obs import TRACK_COLUMNS, validate_obs_table
from ..core.region import BoundingBox, GridMask, Intersection, Region
from ..core.window import TimeWindow, analysis_time, to_timedelta, to_timestamp, window_index


def obs_table(source) -> pd.DataFrame:
    """The observation table of *source*."""
    if hasattr(source, "generate"):
        return source.generate()
    if isinstance(source, pd.DataFrame):
        validate_obs_table(source)
        return source.copy()
    if isinstance(source, (str, Path)):
        from ..io.table import load_table

        return load_table(source)
    raise TypeError(
        "expected a network, an observation table or a file path; "
        f"got {type(source).__name__}."
    )


def source_window(source, table: pd.DataFrame) -> TimeWindow:
    """The source's own window, or the span of its observations."""
    window = getattr(source, "window", None)
    if isinstance(window, TimeWindow):
        return window
    if table.empty:
        raise ValueError("there are no observations to plot.")
    start, end = table["time"].min(), table["time"].max()
    return TimeWindow(start, end if end > start else start + pd.Timedelta(seconds=1))


def tracks_from_obs(table: pd.DataFrame) -> pd.DataFrame:
    """A track table joining each platform's successive observations.

    For sources with no trajectories (a saved table, an obs_seq file).
    Observations without a ``platform_id`` have no track.
    """
    t = table[table["platform_id"].notna()]
    t = (t.groupby(["platform_id", "time"], sort=True)
          .agg(longitude=("longitude", "first"), latitude=("latitude", "first"),
               platform_type=("platform_type", "first"))
          .reset_index())
    t["vertical"] = np.nan
    t["active"] = True
    t["phase"] = None
    return t[list(TRACK_COLUMNS)].sort_values(["time", "platform_id"], kind="mergesort") \
        .reset_index(drop=True)


def track_table(source, table: pd.DataFrame, times) -> pd.DataFrame:
    """Tracks at *times* from a network, or tracks joined from observations."""
    if hasattr(source, "tracks"):
        return source.tracks(times=times)
    return tracks_from_obs(table)


def positions_at(tracks: pd.DataFrame, frame_times) -> pd.DataFrame:
    """Each platform's latest track position at or before each frame time.

    Returns one row per (frame time, platform) where the platform is
    active, between its first and last track time.  Columns are those of
    the track table, with ``time`` the frame time.
    """
    frames = pd.DataFrame({"time": pd.DatetimeIndex(frame_times).astype("datetime64[ns]")})
    if tracks.empty:
        return pd.DataFrame(columns=list(TRACK_COLUMNS))
    tr = tracks.sort_values("time", kind="mergesort")
    span = tr.groupby("platform_id")["time"].agg(["min", "max"])
    parts = []
    for pid, g in tr.groupby("platform_id", sort=True):
        lo, hi = span.loc[pid, "min"], span.loc[pid, "max"]
        f = frames[(frames["time"] >= lo) & (frames["time"] <= hi)]
        if f.empty:
            continue
        m = pd.merge_asof(f, g.drop(columns="time").assign(_t=g["time"].to_numpy()),
                          left_on="time", right_on="_t", direction="backward")
        parts.append(m.drop(columns="_t"))
    if not parts:
        return pd.DataFrame(columns=list(TRACK_COLUMNS))
    out = pd.concat(parts, ignore_index=True)
    return out[out["active"].astype(bool)][list(TRACK_COLUMNS)].reset_index(drop=True)


def snap_to_windows(table: pd.DataFrame, assimilation_frequency, first_analysis) -> pd.DataFrame:
    """Observations with their times moved to their window's analysis time.

    This is how dartobsgen hands observations to ``perfect_model_obs`` when
    it uses a model state: every observation in a window takes the state's
    time.  Plot or animate the result to see how much time is collapsed.
    Adds a column ``true_time`` with the original times.
    """
    t = table.copy()
    t["true_time"] = t["time"]
    t["time"] = analysis_time(t["time"].to_numpy(), first_analysis, assimilation_frequency)
    return t


def default_first_analysis(window: TimeWindow, freq) -> pd.Timestamp:
    """Windows laid end to end from the window start, as :func:`osselab.run_osse` does."""
    return window.start + to_timedelta(freq) / 2


def window_bounds(t, first_analysis, freq) -> tuple[pd.Timestamp, pd.Timestamp, pd.Timestamp]:
    """``(date0, date1, analysis_time)`` of the window holding time *t*."""
    freq = to_timedelta(freq)
    k = int(window_index(np.array([to_timestamp(t).to_datetime64()]), first_analysis, freq)[0])
    a = to_timestamp(first_analysis) + k * freq
    return a - freq / 2, a + freq / 2, a


# ----------------------------------------------------------------------
# Regions and longitudes
# ----------------------------------------------------------------------


def region_parts(region: Region | None) -> tuple[BoundingBox | None, GridMask | None]:
    """The bounding box and land mask inside *region*, if any."""
    parts = region.regions if isinstance(region, Intersection) else [region]
    box = next((r for r in parts if isinstance(r, BoundingBox)), None)
    mask = next((r for r in parts if isinstance(r, GridMask)), None)
    return box, mask


class LonConvention:
    """Plot longitudes in [-180, 180) or [0, 360), whichever keeps the data together."""

    def __init__(self, *lon_arrays):
        lon = np.concatenate([wrap_lon_180(np.asarray(a, dtype=float).ravel())
                              for a in lon_arrays if a is not None and len(a)] or [np.empty(0)])
        self.east = False
        if lon.size:
            span_180 = _span(lon)
            span_360 = _span(np.mod(lon, 360.0))
            # Switch only when it really helps: for data away from the dateline
            # both spans are equal, and rounding in np.mod must not decide.
            self.east = span_360 < span_180 - 1e-6

    def __call__(self, lon):
        lon = wrap_lon_180(np.asarray(lon, dtype=float))
        return np.mod(lon, 360.0) if self.east else lon


def _span(lon):
    return float(np.nanmax(lon) - np.nanmin(lon)) if np.isfinite(lon).any() else 0.0


def break_jumps(lon, lat, limit=180.0):
    """Insert NaN where consecutive longitudes jump by more than *limit* degrees."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    if len(lon) < 2:
        return lon, lat
    cut = np.nonzero(np.abs(np.diff(lon)) > limit)[0] + 1
    return np.insert(lon, cut, np.nan), np.insert(lat, cut, np.nan)


def extent(lon, lat, box: BoundingBox | None, conv: LonConvention, pad=0.05):
    """``(west, east, south, north)`` for the axes."""
    if box is not None:
        w, e = conv(box.lon_min), conv(box.lon_min) + box.width
        return float(w), float(e), box.lat_min, box.lat_max
    lon = conv(lon)
    lat = np.asarray(lat, float)
    if lon.size == 0:
        return -180.0, 180.0, -90.0, 90.0
    w, e, s, n = np.nanmin(lon), np.nanmax(lon), np.nanmin(lat), np.nanmax(lat)
    dx, dy = max(e - w, 1.0) * pad, max(n - s, 1.0) * pad
    return w - dx, e + dx, max(s - dy, -90.0), min(n + dy, 90.0)
