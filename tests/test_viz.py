"""Tracks, plots and animations."""

import numpy as np
import pandas as pd
import pytest

from osselab import (
    BoundingBox,
    Glider,
    GridMask,
    Mooring,
    Network,
    RadiosondeStation,
    Ship,
    SurfaceDrifter,
    TableNetwork,
    TimeWindow,
)
from osselab.core.obs import TRACK_COLUMNS
from osselab.core.window import analysis_time, window_index

WINDOW = TimeWindow("2020-01-01", "2020-01-03")


def _net(region=None):
    return Network(WINDOW, [
        Mooring(-80.0, 9.0, depths=[10], every="6h"),
        SurfaceDrifter(-79.5, 8.5, every="3h"),
        Ship([[-81.5, 8.0], [-79.5, 8.2]], speed_knots=8, underway_every="2h"),
        Glider([[-81.0, 7.5], [-80.5, 7.6]], speed=0.3, max_depth=200, every="30min"),
    ], region=region, seed=1)


# ----------------------------------------------------------------------
# Tracks
# ----------------------------------------------------------------------


def test_tracks_table():
    net = _net()
    trk = net.tracks("6h")
    assert list(trk.columns) == list(TRACK_COLUMNS)
    assert len(trk) == len(net.platforms) * 9
    assert trk["time"].is_monotonic_increasing


def test_tracks_pass_through_observations():
    net = _net()
    obs = net.generate()
    trk = net.tracks(times=np.unique(obs["time"]))
    m = obs.merge(trk, on=["time", "platform_id"], suffixes=("", "_trk"))
    assert len(m) == len(obs)
    assert np.allclose(m["longitude"], m["longitude_trk"])
    assert np.allclose(m["latitude"], m["latitude_trk"])
    assert m["active"].all()


def test_glider_track_vertical_and_phase():
    trk = _net().tracks("10min")
    g = trk[trk["platform_type"] == "glider"]
    assert g["vertical"].between(0, 200).all()
    assert set(g["phase"]) == {"descending", "ascending"}
    assert trk.loc[trk["platform_type"] == "mooring", "phase"].isna().all()


def test_ship_inactive_after_arrival():
    trk = _net().tracks("1h")
    ship = trk[trk["platform_type"] == "ship"]
    assert ship["active"].any() and not ship["active"].all()


def test_balloon_phase():
    net = Network(WINDOW, [RadiosondeStation(-80, 9, launch_times=["00:00"])])
    trk = net.tracks("15min")
    assert set(trk["phase"]) == {"aloft", "ground"}


def test_window_index_and_analysis_time():
    t = np.array(["2020-01-01T12", "2020-01-01T12:00:01", "2020-01-01T11:59"],
                 dtype="datetime64[ns]")
    # windows (00, 12], (12, 24] for first analysis 06, freq 12h
    assert list(window_index(t, "2020-01-01T06", "12h")) == [0, 1, 0]
    assert list(analysis_time(t, "2020-01-01T06", "12h")) == list(
        np.array(["2020-01-01T06", "2020-01-01T18", "2020-01-01T06"], dtype="datetime64[ns]"))


# ----------------------------------------------------------------------
# Data helpers
# ----------------------------------------------------------------------


def test_tracks_from_obs_and_positions_at():
    from osselab.viz import positions_at, tracks_from_obs

    obs = _net().generate()
    trk = tracks_from_obs(obs)
    assert list(trk.columns) == list(TRACK_COLUMNS)
    frames = pd.date_range("2020-01-01", "2020-01-03", freq="1h")
    pos = positions_at(trk, frames)
    # The mooring is held at its position between its 6-hourly samples.
    m = pos[pos["platform_type"] == "mooring"]
    assert len(m) == 49 and np.allclose(m["longitude"], -80.0)


def test_tracks_from_obs_skips_unknown_platforms():
    from osselab.viz import tracks_from_obs

    obs = _net().generate().assign(platform_id=None)
    assert tracks_from_obs(obs).empty


def test_snap_to_windows():
    from osselab.viz import snap_to_windows

    obs = _net().generate()
    s = snap_to_windows(obs, "1D", "2020-01-01T12")
    # 01T00 sits on the open edge of the first window, so goes to the one before.
    assert set(s["time"]) == {pd.Timestamp(t) for t in ("2019-12-31T12", "2020-01-01T12",
                                                         "2020-01-02T12")}
    assert (s["true_time"] == obs["time"]).all()
    assert ((s["time"] - s["true_time"]).abs() <= pd.Timedelta("12h")).all()


def test_lon_convention_across_dateline():
    from osselab.viz._data import LonConvention

    conv = LonConvention(np.array([175.0, -175.0]))
    assert list(conv(np.array([175.0, -175.0]))) == [175.0, 185.0]
    conv = LonConvention(np.array([-82.0, -79.0]))
    assert list(conv(np.array([-82.0]))) == [-82.0]


def test_lon_convention_ignores_rounding_ties():
    # Away from the dateline both spans are equal; np.mod rounding made this
    # pair look narrower in [0, 360) and flipped the map to 278..281.
    from osselab.viz._data import LonConvention

    lon = np.array([-79.82, -81.65])
    assert np.ptp(np.mod(lon, 360.0)) < np.ptp(lon)   # the rounding this guards against
    assert not LonConvention(lon).east


# ----------------------------------------------------------------------
# Plots (headless)
# ----------------------------------------------------------------------

mpl = pytest.importorskip("matplotlib")
mpl.use("Agg")


@pytest.fixture(autouse=True)
def _close():
    yield
    import matplotlib.pyplot as plt

    plt.close("all")


def _mask():
    lon, lat = np.meshgrid(np.arange(-81.95, -79, 0.1), np.arange(7.05, 10, 0.1))
    return GridMask(lon, lat, ~((lon > -80.8) & (lon < -80.2) & (lat > 8.5)))


def test_plot_map_network_with_mask():
    from osselab import viz

    net = _net(region=BoundingBox(-82, -79, 7, 10) & _mask())
    ax = viz.plot_map(net)
    assert ax.get_xlim() == (-82.0, -79.0)
    assert {t.get_text() for t in ax.get_legend().get_texts()} == {
        "mooring", "surface_drifter", "ship", "glider"}


def test_plot_map_from_obs_seq(tmp_path):
    from osselab import viz

    _net().write_obs_seq(tmp_path / "obs_seq.out")
    ax = viz.plot_map(str(tmp_path / "obs_seq.out"))
    assert ax.get_legend().get_texts()[0].get_text() == "(none)"


def test_plot_section_counts_coverage():
    from osselab import viz

    net = _net()
    glider = next(p for p in net.platform_ids if p.startswith("glider"))
    ax = viz.plot_section(net, glider)
    assert ax.yaxis_inverted()
    viz.plot_counts(net, by="platform_type", freq="6h")
    viz.plot_coverage(net, dlon=0.5, dlat=0.5)
    with pytest.raises(ValueError, match="no observations from platform"):
        viz.plot_section(net, "nobody")


def test_animate_frames_and_gif(tmp_path):
    from osselab import viz

    net = _net(region=BoundingBox(-82, -79, 7, 10))
    anim = viz.animate(net, dt="6h", trail="12h", assimilation_frequency="1D",
                       snap_to_windows=True)
    assert len(anim.frame_times) == 9
    for i in range(len(anim.frame_times)):
        artists = anim._func(i)
    assert "window" in artists[2].get_text()
    path = viz.save_animation(anim, tmp_path / "net.gif", fps=4)
    from PIL import Image

    assert Image.open(path).n_frames == 9


def test_animate_table_network_and_html(tmp_path):
    from osselab import viz

    anim = viz.animate(TableNetwork(_net().generate()), dt="12h")
    viz.save_animation(anim, tmp_path / "a.html")
    assert "animation" in (tmp_path / "a.html").read_text().lower()
    with pytest.raises(ValueError, match="unknown animation format"):
        viz.save_animation(anim, tmp_path / "a.avi")


def test_animate_snap_needs_frequency():
    from osselab import viz

    with pytest.raises(ValueError, match="needs assimilation_frequency"):
        viz.animate(_net(), snap_to_windows=True)


def test_animate_background():
    xr = pytest.importorskip("xarray")
    from osselab import viz

    times = pd.date_range("2020-01-01", "2020-01-03", freq="1D")
    lon, lat = np.arange(-82, -79, 0.5), np.arange(7, 10, 0.5)
    data = np.stack([np.full((len(lat), len(lon)), v) for v in (0.0, 1.0, 2.0)])
    da = xr.DataArray(data, dims=("time", "lat", "lon"),
                      coords={"time": times, "lat": lat, "lon": lon}, name="sst")
    anim = viz.animate(_net(), dt="12h", background=da)
    artists = anim._func(1)  # 2020-01-01T12: halfway between 0 and 1
    assert np.allclose(artists[-1].get_array(), 0.5)


def test_animate_html(tmp_path):
    pytest.importorskip("plotly")
    from osselab import viz

    fig = viz.animate_html(_net(), tmp_path / "net.html", dt="6h",
                           assimilation_frequency="1D", snap_to_windows=True)
    assert len(fig.frames) == 9
    # four platform types, two traces each, plus the new-obs trace
    assert len(fig.frames[0].data) == 9
    assert (tmp_path / "net.html").stat().st_size > 1000


# ----------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------

_YAML = """\
window: {start: 2020-01-01, end: 2020-01-02}
region: {lon: [-82, -79], lat: [7, 10]}
platforms:
  - {type: surface_drifter, lon: -80, lat: 8.5, every: 3h}
  - {type: mooring, lon: -81, lat: 9, depths: [10]}
"""


def test_cli_plot_and_animate(tmp_path):
    from osselab.cli import main

    cfg = tmp_path / "net.yaml"
    cfg.write_text(_YAML)
    assert main(["plot", str(cfg), "-o", str(tmp_path / "map.png")]) == 0
    assert (tmp_path / "map.png").stat().st_size > 0
    assert main(["animate", str(cfg), "-o", str(tmp_path / "a.gif"), "--dt", "6h"]) == 0
    assert (tmp_path / "a.gif").exists()


def test_cli_animate_snap_needs_dart(tmp_path, capsys):
    from osselab.cli import main

    cfg = tmp_path / "net.yaml"
    cfg.write_text(_YAML)
    assert main(["animate", str(cfg), "-o", str(tmp_path / "a.gif"), "--snap"]) == 1
    assert "--snap needs a dart: section" in capsys.readouterr().err
