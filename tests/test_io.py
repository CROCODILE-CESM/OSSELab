"""Saving and loading observation tables; TableNetwork."""

import json

import numpy as np
import pandas as pd
import pytest

from osselab import Mooring, Network, TableNetwork, TimeWindow, load_table, save_table

WINDOW = TimeWindow("2020-01-01", "2020-01-02")


def _net():
    return Network(WINDOW, [Mooring(-140, 0, depths=[10, 50], every="6h"),
                            Mooring(170, 5, depths=[10], every="12h", platform_id="m-east")],
                   seed=3)


def _same(a, b):
    pd.testing.assert_frame_equal(a.reset_index(drop=True), b.reset_index(drop=True),
                                  check_dtype=False)


@pytest.mark.parametrize("suffix", [".csv", ".nc"])
def test_round_trip(tmp_path, suffix):
    if suffix == ".nc":
        pytest.importorskip("xarray")
        pytest.importorskip("netCDF4")
    net = _net()
    path = tmp_path / f"net{suffix}"
    net.save(path)
    _same(load_table(path), net.generate())


def test_csv_metadata_sidecar(tmp_path):
    net = _net()
    net.save(tmp_path / "net.csv")
    meta = json.loads((tmp_path / "net.json").read_text())
    assert meta["seed"] == "3"
    assert meta["window_start"] == "2020-01-01T00:00:00"


def test_nc_metadata_attrs(tmp_path):
    xr = pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    _net().save(tmp_path / "net.nc")
    with xr.open_dataset(tmp_path / "net.nc") as ds:
        assert ds.attrs["seed"] == "3"
        assert ds.attrs["n_platforms"] == "2"


def test_parquet_round_trip(tmp_path):
    pytest.importorskip("pyarrow")
    net = _net()
    net.save(tmp_path / "net.parquet")
    _same(load_table(tmp_path / "net.parquet"), net.generate())


def test_missing_platform_columns_survive_csv(tmp_path):
    t = _net().generate()
    t["platform_id"] = None
    t["platform_type"] = None
    save_table(t, tmp_path / "t.csv")
    back = load_table(tmp_path / "t.csv")
    assert back["platform_id"].isna().all()
    assert back["platform_type"].isna().all()


def test_unknown_suffix(tmp_path):
    with pytest.raises(ValueError, match="unknown table format"):
        save_table(_net().generate(), tmp_path / "t.xlsx")


def test_not_a_table(tmp_path):
    (tmp_path / "x.csv").write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="not an observation table"):
        load_table(tmp_path / "x.csv")


def test_obs_seq_fallback(tmp_path):
    net = _net()
    net.write_obs_seq(tmp_path / "obs_seq.out")
    back = load_table(tmp_path / "obs_seq.out")
    assert len(back) == len(net)
    assert back["platform_id"].isna().all()


# ----------------------------------------------------------------------
# TableNetwork
# ----------------------------------------------------------------------


def test_table_network_from_saved(tmp_path):
    net = _net()
    net.save(tmp_path / "net.csv")
    tn = TableNetwork.load(tmp_path / "net.csv")
    assert len(tn) == len(net)
    assert tn.obs_types() == net.obs_types()
    assert tn.window.start == pd.Timestamp("2020-01-01")
    assert tn.window.end == pd.Timestamp("2020-01-02")


def test_table_network_clips_to_window():
    t = _net().generate()
    tn = TableNetwork(t, window=TimeWindow("2020-01-01T06", "2020-01-01T12"))
    assert tn.generate()["time"].between("2020-01-01T06", "2020-01-01T12").all()
    assert 0 < len(tn) < len(t)


def test_table_network_wraps_and_sorts():
    t = _net().generate().iloc[::-1].copy()
    t["longitude"] = t["longitude"] % 360
    g = TableNetwork(t).generate()
    assert g["time"].is_monotonic_increasing
    assert (g["longitude"] < 180).all() and (g["longitude"] >= -180).all()


def test_table_network_single_time_gets_a_window():
    t = _net().generate()
    t = t[t["time"] == t["time"].iloc[0]]
    tn = TableNetwork(t)
    assert tn.window.end > tn.window.start


def test_table_network_rejects_empty():
    with pytest.raises(ValueError, match="no observations"):
        TableNetwork(_net().generate().iloc[:0])


def test_table_network_writes_obs_seq(tmp_path):
    net = _net()
    TableNetwork(net.generate()).write_obs_seq(tmp_path / "o.out")
    back = load_table(tmp_path / "o.out")
    assert np.allclose(np.sort(back["latitude"]), np.sort(net.generate()["latitude"]))
