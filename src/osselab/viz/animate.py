"""Animations of platforms and observations over time (matplotlib)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..core.window import to_timedelta, to_timestamp
from ._data import (
    LonConvention,
    default_first_analysis,
    extent,
    obs_table,
    positions_at,
    source_window,
    track_table,
    window_bounds,
)
from ._data import snap_to_windows as _snap
from .static import _box_edges, _region_and_mask, draw_box, draw_land, finish_map, legend_handles
from .style import styles_for, type_key

_LON_NAMES = ("geolon", "lon", "longitude", "xh", "xt_ocean", "x")
_LAT_NAMES = ("geolat", "lat", "latitude", "yh", "yt_ocean", "y")


def animate(source, *, dt="6h", trail="2D", start=None, end=None, track_dt=None,
            assimilation_frequency=None, first_analysis=None, snap_to_windows=False,
            background=None, background_kw=None, region=None, mask=None, styles=None,
            figsize=(8, 6), interval=200, title=None):
    """Animate platforms moving and observing.

    Each frame shows every active platform at that time, a fading trail of
    where it has been, and the observations taken since the previous frame.

    Parameters
    ----------
    source : Network, TableNetwork, observation table, or path
        A network gives exact tracks from its trajectories; other sources
        join each platform's observations in time order.
    dt : timedelta-like
        Time between frames.
    trail : timedelta-like or None
        Length of each platform's trail.  ``None`` hides trails.
    start, end : datetime-like, optional
        Animate part of the window.
    track_dt : timedelta-like, optional
        Track resolution for trails; defaults to ``dt``.
    assimilation_frequency : timedelta-like, optional
        Show the current assimilation window in the clock.
    first_analysis : datetime-like, optional
        First analysis time; defaults to windows laid end to end from the
        window start, as :func:`osselab.run_osse` does without model output.
    snap_to_windows : bool
        Show observations at their window's analysis time, as dartobsgen
        hands them to ``perfect_model_obs`` with a model state.  Needs
        ``assimilation_frequency``.
    background : xarray.DataArray, optional
        A field with a ``time`` dimension and longitude and latitude
        coordinates (e.g. nature-run SST), linearly interpolated to each
        frame time.
    background_kw : dict, optional
        ``cmap``, ``vmin``, ``vmax``, ``label`` for the background.
    region, mask, styles
        As in :func:`osselab.viz.plot_map`.
    figsize : (float, float)
    interval : int
        Milliseconds between frames when shown interactively.

    Returns
    -------
    matplotlib.animation.FuncAnimation
        Save it with :func:`save_animation`, or display it in a notebook
        with ``IPython.display.HTML(anim.to_jshtml())``.
    """
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation
    from matplotlib.collections import LineCollection

    dt = to_timedelta(dt)
    table = obs_table(source)
    window = source_window(source, table)
    start = window.start if start is None else to_timestamp(start)
    end = window.end if end is None else to_timestamp(end)
    frames = pd.date_range(start, end, freq=dt)
    if len(frames) == 0:
        raise ValueError(f"no frames between {start} and {end}.")

    freq = None if assimilation_frequency is None else to_timedelta(assimilation_frequency)
    if snap_to_windows and freq is None:
        raise ValueError("snap_to_windows needs assimilation_frequency.")
    if freq is not None and first_analysis is None:
        first_analysis = default_first_analysis(window, freq)
    obs = _snap(table, freq, first_analysis) if snap_to_windows else table

    trail = None if trail is None else to_timedelta(trail)
    track_dt = dt if track_dt is None else to_timedelta(track_dt)
    t0 = start - (trail or pd.Timedelta(0))
    track_times = pd.date_range(max(t0, window.start), end, freq=track_dt).union(frames)
    trk = track_table(source, table, track_times)
    trk = trk[trk["active"]]
    now = positions_at(trk, frames)

    box, mask = _region_and_mask(source, region, mask)
    conv = LonConvention(table["longitude"], trk["longitude"], _box_edges(box))
    st = styles_for(list(table["platform_type"]) + list(trk["platform_type"]), styles)
    trk = trk.assign(_x=conv(trk["longitude"]), _k=type_key(trk["platform_type"]))
    now = now.assign(_x=conv(now["longitude"]), _k=type_key(now["platform_type"]))
    obs = obs.assign(_x=conv(obs["longitude"]), _k=type_key(obs["platform_type"]))

    fig, ax = plt.subplots(figsize=figsize)
    if mask is not None:
        draw_land(ax, mask, conv)
    if box is not None:
        draw_box(ax, box, conv)
    bg = _Background(ax, background, conv, background_kw or {}) if background is not None \
        else None

    trails = LineCollection([], linewidths=1.2, zorder=2)
    ax.add_collection(trails)
    # A ring around each platform that observed since the previous frame.
    flashes = ax.scatter([], [], s=170, facecolors="none", linewidths=1.6, zorder=5)
    markers = {pt: ax.scatter([], [], s=45, marker=s["marker"], color=s["color"],
                              edgecolors="k", linewidths=0.5, zorder=4)
               for pt, s in st.items()}
    ax.legend(handles=legend_handles(st), loc="lower right", fontsize="small")
    finish_map(ax, extent(np.concatenate([trk["_x"], obs["_x"]]),
                          np.concatenate([trk["latitude"], obs["latitude"]]), box, conv))
    if title:
        fig.suptitle(title)
    clock = ax.set_title("", fontsize="small", family="monospace", loc="left")

    by_frame = {t: g for t, g in now.groupby("time")}
    obs_t = obs["time"].to_numpy()
    trk_t = trk["time"].to_numpy()
    colors = {pt: s["color"] for pt, s in st.items()}

    def update(i):
        t = frames[i]
        tn = t.to_datetime64()
        # Platforms now.
        cur = by_frame.get(t)
        for pt, sc in markers.items():
            g = None if cur is None else cur[cur["_k"] == pt]
            sc.set_offsets(np.empty((0, 2)) if g is None or g.empty
                           else np.column_stack([g["_x"], g["latitude"]]))
        # Trails, fading with age.
        segs, rgba = [], []
        if trail is not None:
            sel = trk[(trk_t > (t - trail).to_datetime64()) & (trk_t <= tn)]
            for _, g in sel.groupby("platform_id", sort=False):
                if len(g) < 2:
                    continue
                x, y = g["_x"].to_numpy(), g["latitude"].to_numpy()
                # Each segment fades with the age of its newer end.
                age = (tn - g["time"].to_numpy()[1:]) / trail.to_timedelta64()
                keep = np.abs(np.diff(x)) <= 180.0  # no lines across the map
                pts = np.stack([np.column_stack([x[:-1], y[:-1]]),
                                np.column_stack([x[1:], y[1:]])], axis=1)[keep]
                base = np.array(_rgba(colors[g["_k"].iloc[0]], 1.0))
                c = np.tile(base, (len(pts), 1))
                c[:, 3] = 0.85 * (1.0 - np.clip(age[keep], 0.0, 1.0)) + 0.05
                segs.extend(pts)
                rgba.extend(c)
        trails.set_segments(segs)
        trails.set_color(rgba if rgba else "none")
        # Observations since the previous frame.
        new = obs[(obs_t > (t - dt).to_datetime64()) & (obs_t <= tn)]
        n_new = len(new)
        new = new.drop_duplicates(["_x", "latitude", "platform_id"])
        flashes.set_offsets(np.column_stack([new["_x"], new["latitude"]]) if len(new)
                            else np.empty((0, 2)))
        flashes.set_edgecolors([colors[k] for k in new["_k"]] if len(new) else "none")
        flashes.set_sizes([max(40.0, 170.0 * min(1.0, 30.0 / max(len(new), 1)))])
        # Clock.
        n_now = 0 if cur is None else len(cur)
        text = f"{t:%Y-%m-%d %H:%M}   {n_now} platforms, {n_new} obs"
        if freq is not None:
            d0, d1, a = window_bounds(t, first_analysis, freq)
            text += f"\nwindow ({d0:%m-%d %H:%M}, {d1:%m-%d %H:%M}]  analysis {a:%m-%d %H:%M}"
            if snap_to_windows:
                text += "\nobs shown at analysis time"
        clock.set_text(text)
        artists = [trails, flashes, clock, *markers.values()]
        if bg is not None:
            artists.append(bg.update(t))
        return artists

    anim = FuncAnimation(fig, update, frames=len(frames), interval=interval, blit=False)
    anim.frame_times = frames
    return anim


def _rgba(color, alpha):
    from matplotlib.colors import to_rgba

    return to_rgba(color, alpha)


class _Background:
    """A time-varying field drawn under the platforms."""

    def __init__(self, ax, da, conv, kw):
        if "time" not in da.dims:
            raise ValueError("background needs a 'time' dimension.")
        lon_name = next((n for n in _LON_NAMES if n in da.coords), None)
        lat_name = next((n for n in _LAT_NAMES if n in da.coords), None)
        if lon_name is None or lat_name is None:
            raise ValueError(f"background needs longitude and latitude coordinates, "
                             f"named one of {_LON_NAMES} and {_LAT_NAMES}.")
        da = da.squeeze(drop=True)
        if da.ndim != 3:
            raise ValueError(f"background must be (time, y, x) after squeezing; "
                             f"got dims {da.dims}.")
        self.da = da.transpose("time", ...)
        self.times = pd.DatetimeIndex(self.da["time"].values).asi8
        lon, lat = da[lon_name].values, da[lat_name].values
        if lon.ndim == 1 and lat.ndim == 1:
            lon, lat = np.meshgrid(lon, lat)
        lon = conv(lon)
        if np.nanmax(lon) - np.nanmin(lon) > 180:
            lon = np.rad2deg(np.unwrap(np.deg2rad(lon), axis=-1))
        values = self.da.values
        vmin = kw.get("vmin", np.nanpercentile(values, 2))
        vmax = kw.get("vmax", np.nanpercentile(values, 98))
        self.mesh = ax.pcolormesh(lon, lat, np.ma.masked_invalid(values[0]), shading="nearest",
                                  cmap=kw.get("cmap", "RdYlBu_r"), vmin=vmin, vmax=vmax,
                                  zorder=1)
        ax.figure.colorbar(self.mesh, ax=ax, shrink=0.8,
                           label=kw.get("label", da.attrs.get("long_name", da.name or "")))

    def field(self, t):
        """The field at time *t*, linear between the nearest two times."""
        tn = pd.Timestamp(t).value
        i = int(np.searchsorted(self.times, tn))
        values = self.da.values
        if i <= 0:
            return values[0]
        if i >= len(self.times):
            return values[-1]
        w = (tn - self.times[i - 1]) / (self.times[i] - self.times[i - 1])
        return (1.0 - w) * values[i - 1] + w * values[i]

    def update(self, t):
        self.mesh.set_array(np.ma.masked_invalid(self.field(t)))
        return self.mesh


def save_animation(anim, path, *, fps=None, dpi=100) -> Path:
    """Save an animation as ``.gif``, ``.mp4`` (needs ffmpeg) or ``.html``.

    ``fps`` defaults to the animation's own speed.
    """
    path = Path(path)
    fps = fps or max(1, round(1000 / anim._interval))
    suffix = path.suffix.lower()
    if suffix == ".gif":
        from matplotlib.animation import PillowWriter

        anim.save(path, writer=PillowWriter(fps=fps), dpi=dpi)
    elif suffix == ".mp4":
        from matplotlib.animation import FFMpegWriter

        if not FFMpegWriter.isAvailable():
            raise RuntimeError("saving .mp4 needs ffmpeg on the PATH; save a .gif instead.")
        anim.save(path, writer=FFMpegWriter(fps=fps), dpi=dpi)
    elif suffix == ".html":
        path.write_text(anim.to_jshtml(fps=fps))
    else:
        raise ValueError(f"unknown animation format {suffix!r}; use .gif, .mp4 or .html.")
    return path
