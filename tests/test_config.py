"""YAML configuration."""

import textwrap

import numpy as np
import pandas as pd
import pytest

from osselab import ArgoFloat, Mooring, Platform, Ship, load_config
from osselab.core.region import BoundingBox, GridMask, Intersection
from osselab.io.config import ConfigError, config_from_dict

BASE = {
    "window": {"start": "2020-01-01", "end": "2020-01-03"},
    "platforms": [{"type": "mooring", "lon": -140, "lat": 0, "depths": [10], "every": "6h"}],
}


def _cfg(**changes):
    d = {**BASE, **changes}
    return config_from_dict(d)


def _write(tmp_path, text, name="cfg.yaml"):
    p = tmp_path / name
    p.write_text(textwrap.dedent(text))
    return p


def test_minimal():
    cfg = _cfg()
    net = cfg.network
    assert cfg.dart is None
    assert isinstance(net.platforms[0], Mooring)
    assert net.window.start == pd.Timestamp("2020-01-01")
    assert net.region is None and net.seed == 0
    assert len(net) == 2 * 9  # two sensors, 6-hourly over two days


def test_yaml_matches_python(tmp_path):
    p = _write(tmp_path, """
        window: {start: 2020-01-01, end: 2020-01-03}
        seed: 7
        platforms:
          - {type: mooring, lon: -140, lat: 0, depths: [10, 50], every: 6h,
             sensors: {MOORING_TEMPERATURE: 0.1}}
    """)
    from osselab import Network, TimeWindow

    yaml_net = load_config(p).network
    py_net = Network(TimeWindow("2020-01-01", "2020-01-03"),
                     [Mooring(-140, 0, depths=[10, 50], every="6h",
                              sensors=[("MOORING_TEMPERATURE", 0.1)])], seed=7)
    pd.testing.assert_frame_equal(yaml_net.generate(), py_net.generate())


def test_sensors_as_pairs():
    cfg = _cfg(platforms=[{"type": "mooring", "lon": 0, "lat": 0, "depths": [10],
                           "sensors": [["MOORING_TEMPERATURE", 0.2]]}])
    t = cfg.network.generate()
    assert set(t["type"]) == {"MOORING_TEMPERATURE"}
    assert np.allclose(t["obs_err_var"], 0.04)


def test_region_bbox_clips():
    cfg = _cfg(region={"lon": [-150, -130], "lat": [-5, 5]},
               platforms=[{"type": "mooring", "lon": -140, "lat": 0, "depths": [10]},
                          {"type": "mooring", "lon": 0, "lat": 0, "depths": [10]}])
    assert isinstance(cfg.network.region, BoundingBox)
    assert (cfg.network.generate()["longitude"] == -140).all()


def test_ship_speed_knots_and_underway():
    cfg = _cfg(platforms=[{"type": "ship", "waypoints": [[-140, 0], [-130, 0]],
                           "speed_knots": 12, "underway_every": "1h",
                           "underway_sensors": {"CTD_TEMPERATURE": 0.2}}])
    ship = cfg.network.platforms[0]
    assert isinstance(ship, Ship)
    assert set(cfg.network.generate()["type"]) == {"CTD_TEMPERATURE"}


def test_deploy_random_in_region():
    cfg = _cfg(region={"lon": [-150, -130], "lat": [-5, 5]},
               platforms=[{"type": "argo_float", "deploy": {"random_in_region": 4, "seed": 2},
                           "cycle": "1D"}])
    ps = cfg.network.platforms
    assert len(ps) == 4 and all(isinstance(p, ArgoFloat) for p in ps)
    assert cfg.network.platform_ids == ("argo_float-0", "argo_float-1",
                                        "argo_float-2", "argo_float-3")


def test_deploy_time_is_an_argument_not_a_fleet():
    cfg = _cfg(platforms=[{"type": "argo_float", "lon": -140, "lat": 0,
                           "deploy": "2020-01-01T06", "cycle": "1D"}])
    t = cfg.network.generate()
    assert (t["time"].dt.hour == 6).all()


def test_deploy_grid_and_prefix():
    cfg = _cfg(region={"lon": [-150, -130], "lat": [-5, 5]},
               platforms=[{"type": "mooring", "depths": [10],
                           "deploy": {"grid": {"dlon": 10, "dlat": 5}, "id_prefix": "tao"}}])
    assert cfg.network.platform_ids == ("tao-0", "tao-1", "tao-2", "tao-3")


def test_deploy_at_and_own_region():
    cfg = _cfg(platforms=[{"type": "mooring", "depths": [10],
                           "deploy": {"at": [[-140, 0], [-130, 2]]}}])
    assert len(cfg.network.platforms) == 2
    cfg = _cfg(platforms=[{"type": "mooring", "depths": [10],
                           "deploy": {"random_in_region": 2,
                                      "region": {"lon": [10, 20], "lat": [0, 1]}}}])
    t = cfg.network.generate()
    assert t["longitude"].between(10, 20).all()


@pytest.fixture
def mask_nc(tmp_path):
    xr = pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    lon, lat = np.meshgrid(np.arange(-149.5, -130, 1.0), np.arange(-4.5, 5, 1.0))
    wet = (lon > -140).astype(float)  # land in the west half
    xr.Dataset({"wet": (("y", "x"), wet), "geolon": (("y", "x"), lon),
                "geolat": (("y", "x"), lat)}).to_netcdf(tmp_path / "static.nc")
    return tmp_path / "static.nc"


def test_mask_region_and_ocean_only(tmp_path, mask_nc):
    p = _write(tmp_path, """
        window: {start: 2020-01-01, end: 2020-01-02}
        region: {lon: [-150, -130], lat: [-5, 5], mask: {nc: static.nc}}
        platforms:
          - {type: mooring, depths: [10], deploy: {random_in_region: 10}}
    """)
    net = load_config(p).network  # mask path is relative to the YAML
    assert isinstance(net.region, Intersection)
    assert all(p.motion.lon > -140 for p in net.platforms)


def test_ocean_only_needs_mask():
    with pytest.raises(ConfigError, match="ocean_only needs region.mask"):
        _cfg(region={"lon": [0, 1], "lat": [0, 1]},
             platforms=[{"type": "mooring", "deploy": {"random_in_region": 1,
                                                       "ocean_only": True}}])


def test_custom_platform_track_file(tmp_path):
    (tmp_path / "auv.csv").write_text(
        "time,lon,lat,depth\n2020-01-01T00,-140,0,10\n2020-01-02T00,-139,0,30\n")
    p = _write(tmp_path, """
        window: {start: 2020-01-01, end: 2020-01-02}
        platforms:
          - type: custom
            platform_id: auv-1
            motion: {type: track_file, path: auv.csv, vertical: depth}
            schedule: {every: 6h}
            instruments:
              - {obs_type: GLIDER_TEMPERATURE, vert_unit: height (m), levels: null,
                 error_std: 0.05}
    """)
    net = load_config(p).network
    assert isinstance(net.platforms[0], Platform)
    t = net.generate()
    assert list(t["platform_id"].unique()) == ["auv-1"]
    assert np.allclose(t["vertical"], [10, 15, 20, 25, 30])


@pytest.mark.parametrize("motion", [
    {"type": "stationary", "lon": 0, "lat": 0},
    {"type": "waypoint_track", "waypoints": [[0, 0], [10, 0]], "speed_knots": 10},
    {"type": "random_drift", "lon": 0, "lat": 0},
    {"type": "sawtooth", "max_depth": 200,
     "horizontal": {"type": "stationary", "lon": 0, "lat": 0}},
])
def test_custom_motions(motion):
    cfg = _cfg(platforms=[{"type": "custom", "motion": motion,
                           "schedule": {"at_times": ["00:00", "12:00"]},
                           "instruments": [{"obs_type": "GLIDER_TEMPERATURE",
                                            "vert_unit": "height (m)", "levels": [5],
                                            "error_std": 0.1}]}])
    assert len(cfg.network) == 5  # 00 and 12 UTC over 2 days, both ends included


def test_custom_balloon():
    cfg = _cfg(platforms=[{"type": "custom",
                           "motion": {"type": "balloon_ascent", "lon": 0, "lat": 0,
                                      "launches": {"at_times": ["00:00"]}},
                           "schedule": {"every": "10min"},
                           "instruments": [{"obs_type": "RADIOSONDE_TEMPERATURE",
                                            "vert_unit": "pressure (Pa)", "levels": None,
                                            "error_std": 1.0}]}])
    assert len(cfg.network) > 0


def test_dart_section(tmp_path):
    p = _write(tmp_path, """
        window: {start: 2020-01-01, end: 2020-01-02}
        platforms: [{type: mooring, lon: 0, lat: 0}]
        dart:
          pmo_run_dir: run
          assimilation_frequency: 1D
          model_output: hist/*.nc
          max_workers: 2
    """)
    d = load_config(p).dart
    assert d.pmo_run_dir == tmp_path / "run"
    assert d.output_dir == tmp_path / "obs_out"
    assert d.model_output == str(tmp_path / "hist/*.nc")
    assert d.assimilation_frequency == pd.Timedelta("1D")
    assert d.max_workers == 2 and d.check_obs_kinds


def test_run_without_dart_section():
    with pytest.raises(ConfigError, match="no dart: section"):
        _cfg().run()


@pytest.mark.parametrize("changes, match", [
    ({"windw": {}}, "unknown top-level key"),
    ({"window": {"start": "2020-01-02"}}, "missing required key 'end'"),
    ({"window": {"start": "2020-01-02", "end": "2020-01-01"}}, "window"),
    ({"platforms": []}, "non-empty list"),
    ({"platforms": [{"type": "submarine"}]}, r"platforms\[0\] \(submarine\)"),
    ({"platforms": [{"type": "mooring", "lon": 0, "lat": 0, "colour": "red"}]},
     r"platforms\[0\] \(mooring\).*colour"),
    ({"platforms": [{"type": "mooring", "deploy": {"grid": {"dlon": 1, "dlat": 1}}}]},
     "needs a region"),
    ({"platforms": [{"type": "mooring", "deploy": {"at": [[0, 0]], "extra": 1}}]},
     "unknown key"),
    ({"platforms": [{"type": "mooring", "deploy": {}}]}, "deploy needs"),
    ({"platforms": [{"type": "custom", "motion": {"type": "teleport"}}]},
     "unknown motion type"),
    ({"platforms": [{"type": "custom", "motion": {"type": "stationary", "lon": 0, "lat": 0},
                     "schedule": {"often": True}, "instruments": []}]}, "schedule needs"),
    ({"platforms": [{"type": "custom", "motion": {"type": "stationary", "lon": 0, "lat": 0},
                     "schedule": {"every": "1h"},
                     "instruments": [{"obs_type": "X", "vert_unit": "height (m)",
                                      "error_std": 1}]}]}, "'levels'"),
    ({"region": {"lon": [0, 1]}}, "region"),
    ({"region": {"lon": [0, 1], "lat": [0, 1], "shape": "round"}}, "unknown key"),
    ({"dart": {"assimilation_frequency": "1D"}}, "pmo_run_dir"),
    ({"dart": {"pmo_run_dir": ".", "assimilation_frequency": "1D", "workers": 2}},
     "unknown key"),
])
def test_errors(changes, match):
    with pytest.raises(ConfigError, match=match):
        _cfg(**changes)


def test_not_a_mapping():
    with pytest.raises(ConfigError, match="mapping"):
        config_from_dict(["window"])


def test_example_mask_helper_is_gridmask(mask_nc):
    assert isinstance(GridMask.from_netcdf(mask_nc), GridMask)
