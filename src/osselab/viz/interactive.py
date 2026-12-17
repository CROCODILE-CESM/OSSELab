"""Interactive animation in one HTML file (plotly)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..core.window import to_timedelta, to_timestamp
from ._data import (
    LonConvention,
    break_jumps,
    extent,
    obs_table,
    positions_at,
    source_window,
    track_table,
)
from ._data import snap_to_windows as _snap
from .static import _box_edges, _region_and_mask
from .style import styles_for, type_key

_SYMBOLS = {"s": "square", "o": "circle", "^": "triangle-up", "v": "triangle-down",
            "D": "diamond", "*": "star", "P": "cross", "X": "x"}


def animate_html(source, path=None, *, dt="6h", trail="2D", start=None, end=None,
                 assimilation_frequency=None, first_analysis=None, snap_to_windows=False,
                 region=None, styles=None, title=None, height=650, include_plotlyjs=True,
                 frame_ms=200):
    """An interactive animation: play, pause, scrub, hover for platform ids.

    Arguments are as in :func:`osselab.viz.animate`.  Writes *path* (one
    HTML file) when given.  ``include_plotlyjs=True`` embeds plotly so the
    file works offline (about 4 MB); ``"cdn"`` makes it small but needs a
    network connection to view.

    Returns
    -------
    plotly.graph_objects.Figure
    """
    import plotly.graph_objects as go

    dt = to_timedelta(dt)
    table = obs_table(source)
    window = source_window(source, table)
    start = window.start if start is None else to_timestamp(start)
    end = window.end if end is None else to_timestamp(end)
    frames_t = pd.date_range(start, end, freq=dt)
    if len(frames_t) == 0:
        raise ValueError(f"no frames between {start} and {end}.")
    if snap_to_windows:
        if assimilation_frequency is None:
            raise ValueError("snap_to_windows needs assimilation_frequency.")
        freq = to_timedelta(assimilation_frequency)
        first = window.start + freq / 2 if first_analysis is None else first_analysis
        table_shown = _snap(table, freq, first)
    else:
        table_shown = table

    trail = None if trail is None else to_timedelta(trail)
    track_times = pd.date_range(max(start - (trail or pd.Timedelta(0)), window.start), end,
                                freq=dt).union(frames_t)
    trk = track_table(source, table, track_times)
    trk = trk[trk["active"]]
    now = positions_at(trk, frames_t)

    box, _ = _region_and_mask(source, region, None)
    conv = LonConvention(table["longitude"], trk["longitude"], _box_edges(box))
    st = styles_for(list(table["platform_type"]) + list(trk["platform_type"]), styles)
    trk = trk.assign(_x=conv(trk["longitude"]), _k=type_key(trk["platform_type"]))
    now = now.assign(_x=conv(now["longitude"]), _k=type_key(now["platform_type"]))
    obs = table_shown.assign(_x=conv(table_shown["longitude"]),
                             _k=type_key(table_shown["platform_type"]))
    types = list(st)
    by_frame = {t: g for t, g in now.groupby("time")}
    obs_t, trk_t = obs["time"].to_numpy(), trk["time"].to_numpy()

    def traces(t):
        tn = t.to_datetime64()
        cur = by_frame.get(t, now.iloc[:0])
        out = []
        for pt in types:
            s = st[pt]
            xs, ys = [], []
            if trail is not None:
                sel = trk[(trk["_k"] == pt) & (trk_t > (t - trail).to_datetime64())
                          & (trk_t <= tn)]
                for _, g in sel.groupby("platform_id", sort=False):
                    x, y = break_jumps(g["_x"].to_numpy(), g["latitude"].to_numpy())
                    xs.extend([*x, None])
                    ys.extend([*y, None])
            out.append(go.Scattergeo(lon=xs, lat=ys, mode="lines", hoverinfo="skip",
                                     line={"color": s["color"], "width": 1.5},
                                     opacity=0.6, showlegend=False, legendgroup=pt))
            g = cur[cur["_k"] == pt]
            out.append(go.Scattergeo(
                lon=g["_x"], lat=g["latitude"], mode="markers", name=pt, legendgroup=pt,
                text=g["platform_id"], hovertemplate="%{text}<br>%{lon:.2f}, %{lat:.2f}"
                                                     "<extra></extra>",
                marker={"color": s["color"], "symbol": _SYMBOLS.get(s["marker"], "circle"),
                        "size": 9, "line": {"color": "black", "width": 0.5}}))
        new = obs[(obs_t > (t - dt).to_datetime64()) & (obs_t <= tn)]
        n_new = len(new)
        new = new.drop_duplicates(["_x", "latitude", "platform_id"])
        out.append(go.Scattergeo(
            lon=new["_x"], lat=new["latitude"], mode="markers", name="new obs",
            text=new["type"], hovertemplate="%{text}<extra></extra>",
            marker={"size": 13, "color": "rgba(0,0,0,0)",
                    "line": {"color": [st[k]["color"] for k in new["_k"]], "width": 1.5}}))
        return out, f"{t:%Y-%m-%d %H:%M}: {len(cur)} platforms, {n_new} obs"

    frames, labels = [], []
    for t in frames_t:
        data, label = traces(t)
        frames.append(go.Frame(data=data, name=f"{t:%Y-%m-%d %H:%M}",
                               layout={"title": {"text": label}}))
        labels.append(f"{t:%Y-%m-%d %H:%M}")

    w, e, s, n = extent(np.concatenate([trk["_x"], obs["_x"]]),
                        np.concatenate([trk["latitude"], obs["latitude"]]), box, conv)
    fig = go.Figure(data=frames[0].data, frames=frames)
    play = {"frame": {"duration": frame_ms, "redraw": True}, "fromcurrent": True,
            "transition": {"duration": 0}}
    fig.update_layout(
        title={"text": frames[0].layout.title.text if title is None else title},
        height=height,
        geo={"projection": {"type": "equirectangular"}, "showland": True,
             "landcolor": "rgb(225,225,225)", "showcoastlines": True,
             "lonaxis": {"range": [w, e]}, "lataxis": {"range": [s, n]},
             "center": {"lon": (w + e) / 2, "lat": (s + n) / 2}},
        updatemenus=[{"type": "buttons", "x": 0.0, "y": 0.0, "xanchor": "left",
                      "yanchor": "top", "direction": "left",
                      "buttons": [
                          {"label": "Play", "method": "animate", "args": [None, play]},
                          {"label": "Pause", "method": "animate",
                           "args": [[None], {"frame": {"duration": 0, "redraw": False},
                                             "mode": "immediate"}]}]}],
        sliders=[{"active": 0, "x": 0.12, "len": 0.88, "y": 0.0,
                  "currentvalue": {"prefix": ""},
                  "steps": [{"label": lab, "method": "animate",
                             "args": [[lab], {"frame": {"duration": 0, "redraw": True},
                                              "mode": "immediate"}]}
                            for lab in labels]}],
    )
    if path is not None:
        fig.write_html(Path(path), include_plotlyjs=include_plotlyjs, auto_play=False)
    return fig
