"""Static plots: maps, sections, counts and coverage (matplotlib)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.window import to_timedelta
from ._data import (
    LonConvention,
    break_jumps,
    extent,
    obs_table,
    region_parts,
    source_window,
    track_table,
)
from .style import styles_for, type_key


def _axes(ax, figsize=(8, 6)):
    if ax is not None:
        return ax
    import matplotlib.pyplot as plt

    return plt.subplots(figsize=figsize)[1]


def _region_and_mask(source, region, mask):
    box, region_mask = region_parts(region if region is not None
                                    else getattr(source, "region", None))
    return box, (mask if mask is not None else region_mask)


def _box_edges(box):
    """The box's west and east edges, so the longitude convention keeps it whole."""
    return None if box is None else np.array([box.lon_min, box.lon_min + box.width])


def draw_land(ax, mask, conv, color="0.85"):
    """Shade the cells a :class:`~osselab.GridMask` leaves out (land)."""
    from matplotlib.colors import ListedColormap

    land = np.ma.masked_where(mask.mask, np.ones(mask.mask.shape))
    lon = conv(mask.lon)
    if np.nanmax(lon) - np.nanmin(lon) > 180:  # the grid wraps: draw it unwrapped
        lon = np.rad2deg(np.unwrap(np.deg2rad(lon), axis=-1))
    ax.pcolormesh(lon, mask.lat, land, cmap=ListedColormap([color]), shading="nearest",
                  zorder=0)


def draw_box(ax, box, conv, **kw):
    """Outline a :class:`~osselab.BoundingBox`."""
    w = float(conv(box.lon_min))
    e = w + box.width
    kw = {"color": "0.4", "lw": 1.0, "ls": "--", **kw}
    ax.plot([w, e, e, w, w], [box.lat_min, box.lat_min, box.lat_max, box.lat_max,
                              box.lat_min], **kw)


def legend_handles(styles: dict, size=7):
    """Legend entries, one per platform type."""
    from matplotlib.lines import Line2D

    return [Line2D([], [], ls="", marker=s["marker"], color=s["color"], markersize=size,
                   markeredgecolor="k", markeredgewidth=0.5, label=pt)
            for pt, s in styles.items()]


def finish_map(ax, ext, title=None):
    w, e, s, n = ext
    ax.set_xlim(w, e)
    ax.set_ylim(s, n)
    mid = np.deg2rad((s + n) / 2)
    ax.set_aspect(1.0 / max(np.cos(mid), 0.1))
    ax.set_xlabel("longitude (°E)")
    ax.set_ylabel("latitude (°N)")
    if title:
        ax.set_title(title)


def plot_map(source, ax=None, *, tracks=True, dt="1h", observations=True, region=None,
             mask=None, styles=None, legend=True, title=None):
    """Map of platform tracks and observation positions.

    Parameters
    ----------
    source : Network, TableNetwork, observation table, or path
        A network gives tracks from its trajectories.  Other sources join
        each platform's observations in time order.
    ax : matplotlib Axes, optional
    tracks : bool
        Draw each platform's path while it is active.
    dt : timedelta-like
        Track resolution for networks.
    observations : bool
        Mark each observing position.
    region : Region, optional
        Defaults to the network's region.  Its box is outlined and sets
        the map extent; its :class:`~osselab.GridMask` is drawn as land.
    mask : GridMask, optional
        Land to draw, if not in ``region``.
    styles : dict, optional
        Per platform type overrides, see :mod:`osselab.viz.style`.

    Returns
    -------
    matplotlib Axes
    """
    ax = _axes(ax)
    table = obs_table(source)
    window = source_window(source, table)
    box, mask = _region_and_mask(source, region, mask)
    trk = None
    if tracks:
        times = pd.date_range(window.start, window.end, freq=to_timedelta(dt))
        trk = track_table(source, table, times)
    conv = LonConvention(table["longitude"], None if trk is None else trk["longitude"],
                         _box_edges(box))
    types = list(table["platform_type"]) + ([] if trk is None else list(trk["platform_type"]))
    st = styles_for(types, styles)

    if mask is not None:
        draw_land(ax, mask, conv)
    if box is not None:
        draw_box(ax, box, conv)
    if trk is not None and not trk.empty:
        for (pid, pt), g in trk.groupby(["platform_id", type_key(trk["platform_type"])]):
            lon = np.where(g["active"], conv(g["longitude"]), np.nan)
            x, y = break_jumps(lon, g["latitude"].to_numpy())
            ax.plot(x, y, color=st[pt]["color"], lw=1.0, alpha=0.7, zorder=2)
    if observations and not table.empty:
        pos = table.drop_duplicates(["time", "longitude", "latitude", "platform_id"])
        for pt, g in pos.groupby(type_key(pos["platform_type"])):
            ax.scatter(conv(g["longitude"]), g["latitude"], s=10, marker=st[pt]["marker"],
                       color=st[pt]["color"], edgecolors="k", linewidths=0.3, zorder=3)
    lon_all = conv(table["longitude"]) if trk is None else np.concatenate(
        [conv(table["longitude"]), conv(trk.loc[trk["active"], "longitude"])])
    lat_all = table["latitude"].to_numpy() if trk is None else np.concatenate(
        [table["latitude"], trk.loc[trk["active"], "latitude"]])
    finish_map(ax, extent(lon_all, lat_all, box, conv),
               title or f"{len(table)} observations, {window.start:%Y-%m-%d} "
                        f"to {window.end:%Y-%m-%d}")
    if legend and st:
        ax.legend(handles=legend_handles(st), loc="best", fontsize="small")
    return ax


def plot_section(source, platform_id, ax=None, *, dt="10min", styles=None, title=None):
    """Time against vertical position for one platform, coloured by obs type.

    The vertical axis points down for depths (``height (m)`` as the ocean
    presets use it) and pressure.  For a network, the platform's own
    vertical path (a glider's dives) is drawn behind the observations.

    Returns
    -------
    matplotlib Axes
    """
    ax = _axes(ax, figsize=(9, 4))
    table = obs_table(source)
    obs = table[table["platform_id"] == platform_id]
    if obs.empty:
        raise ValueError(f"no observations from platform {platform_id!r}.")
    if hasattr(source, "tracks"):
        window = source_window(source, table)
        lo, hi = max(obs["time"].min(), window.start), min(obs["time"].max(), window.end)
        times = pd.date_range(lo, hi, freq=to_timedelta(dt))
        trk = source.tracks(times=times)
        trk = trk[(trk["platform_id"] == platform_id) & trk["active"]]
        if trk["vertical"].notna().any():
            ax.plot(trk["time"], trk["vertical"], color="0.6", lw=0.8, zorder=1)
    groups = list(obs.groupby("type"))
    for i, (obs_type, g) in enumerate(groups):
        # Types often share positions: draw later ones smaller so all show.
        size = 30.0 * (1.0 - 0.6 * i / max(len(groups) - 1, 1))
        ax.scatter(g["time"], g["vertical"], s=size, label=obs_type, zorder=2 + i,
                   edgecolors="none")
    units = obs["vert_unit"].unique()
    ax.set_ylabel(", ".join(units))
    if set(units) & {"height (m)", "pressure (Pa)"}:
        ax.invert_yaxis()
    ax.legend(fontsize="small", loc="best")
    ptype = obs["platform_type"].iloc[0]
    ax.set_title(title or f"{platform_id}" + (f" ({ptype})" if ptype else ""))
    ax.figure.autofmt_xdate()
    return ax


def plot_counts(source, ax=None, *, by="type", freq="1D", title=None):
    """Number of observations per time bin, one line per ``by`` value.

    ``by`` is any observation-table column, e.g. ``"type"`` or
    ``"platform_type"``.

    Returns
    -------
    matplotlib Axes
    """
    ax = _axes(ax, figsize=(9, 4))
    table = obs_table(source)
    key = table[by].fillna("(none)") if table[by].dtype == object else table[by]
    counts = (table.assign(_k=key)
              .groupby([pd.Grouper(key="time", freq=to_timedelta(freq)), "_k"])
              .size().unstack(fill_value=0))
    for col in counts.columns:
        ax.step(counts.index, counts[col], where="post", label=str(col))
    ax.set_ylabel(f"observations per {freq if isinstance(freq, str) else to_timedelta(freq)}")
    ax.legend(fontsize="small", loc="best")
    ax.set_title(title or f"observations by {by}")
    ax.figure.autofmt_xdate()
    return ax


def plot_coverage(source, ax=None, *, dlon=1.0, dlat=1.0, obs_type=None, region=None,
                  mask=None, cmap="viridis", title=None):
    """Observations per grid cell over the whole window.

    Parameters
    ----------
    dlon, dlat : float
        Cell size, degrees.
    obs_type : str, optional
        Count only this obs type.

    Returns
    -------
    matplotlib Axes
    """
    ax = _axes(ax)
    table = obs_table(source)
    if obs_type is not None:
        table = table[table["type"] == obs_type]
    if table.empty:
        raise ValueError("there are no observations to count.")
    box, mask = _region_and_mask(source, region, mask)
    conv = LonConvention(table["longitude"], _box_edges(box))
    lon, lat = conv(table["longitude"]), table["latitude"].to_numpy()
    w, e, s, n = extent(lon, lat, box, conv, pad=0.0)
    x_edges = np.arange(np.floor(w / dlon) * dlon, e + dlon, dlon)
    y_edges = np.arange(np.floor(s / dlat) * dlat, n + dlat, dlat)
    counts, _, _ = np.histogram2d(lon, lat, bins=[x_edges, y_edges])
    if mask is not None:
        draw_land(ax, mask, conv)
    if box is not None:
        draw_box(ax, box, conv)
    mesh = ax.pcolormesh(x_edges, y_edges, np.ma.masked_equal(counts.T, 0), cmap=cmap,
                         zorder=1)
    ax.figure.colorbar(mesh, ax=ax, label="observations per cell")
    finish_map(ax, (x_edges[0], x_edges[-1], y_edges[0], y_edges[-1]),
               title or f"coverage{'' if obs_type is None else ': ' + obs_type}")
    return ax
