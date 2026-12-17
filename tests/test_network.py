"""Network: ids, seeding, clipping, ordering, obs_seq round trip."""

import numpy as np
import pandas as pd
import pytest

from osselab import (
    BoundingBox,
    Every,
    Instrument,
    Mooring,
    Motion,
    Network,
    Platform,
    Stationary,
    TimeWindow,
    read_obs_seq,
)
from osselab.core.obs import OBS_COLUMNS
from osselab.io.obs_seq import dart_time

DAY = TimeWindow("2020-01-01", "2020-01-02")
SST = Instrument("SATELLITE_BLENDED_SST", "surface (m)", 0.0, 0.3)


class RandomSpot(Motion):
    """Test motion: a random fixed position drawn from the generator."""

    def realize(self, window, rng):
        return Stationary(rng.uniform(-180, 180), rng.uniform(-60, 60))


def _random_platform(pid=None):
    return Platform(RandomSpot(), Every("6h"), [SST], platform_id=pid)


class TestIds:
    def test_auto_ids_numbered_by_type(self):
        net = Network(DAY, [Mooring(0, 0), _random_platform(), Mooring(1, 1)])
        assert net.platform_ids == ("mooring-0", "custom-0", "mooring-1")

    def test_auto_ids_avoid_explicit_ones(self):
        net = Network(DAY, [Mooring(0, 0, platform_id="mooring-0"), Mooring(1, 1)])
        assert net.platform_ids == ("mooring-0", "mooring-1")

    def test_duplicate_ids_rejected(self):
        with pytest.raises(ValueError, match="unique"):
            Network(DAY, [Mooring(0, 0, platform_id="a"), Mooring(1, 1, platform_id="a")])

    def test_platform_objects_not_modified(self):
        m = Mooring(0, 0)
        Network(DAY, [m]).generate()
        assert m.platform_id is None

    def test_type_checks(self):
        with pytest.raises(TypeError):
            Network(("2020-01-01", "2020-01-02"), [])
        with pytest.raises(TypeError):
            Network(DAY, ["mooring"])
        with pytest.raises(TypeError):
            Network(DAY, [], region=(0, 10, 0, 10))


class TestSeeding:
    def test_same_seed_same_network(self):
        a = Network(DAY, [_random_platform("p1"), _random_platform("p2")], seed=7)
        b = Network(DAY, [_random_platform("p1"), _random_platform("p2")], seed=7)
        pd.testing.assert_frame_equal(a.generate(), b.generate())

    def test_different_seed_different_network(self):
        a = Network(DAY, [_random_platform("p1")], seed=1).generate()
        b = Network(DAY, [_random_platform("p1")], seed=2).generate()
        assert not np.allclose(a["longitude"], b["longitude"])

    def test_adding_a_platform_leaves_others_unchanged(self):
        alone = Network(DAY, [_random_platform("p1")], seed=3).generate()
        crowd = Network(
            DAY, [_random_platform("p0"), _random_platform("p1"), Mooring(0, 0)], seed=3
        ).generate()
        p1 = crowd[crowd["platform_id"] == "p1"].reset_index(drop=True)
        pd.testing.assert_frame_equal(alone, p1)

    def test_platforms_get_different_draws(self):
        t = Network(DAY, [_random_platform("p1"), _random_platform("p2")]).generate()
        lons = t.groupby("platform_id")["longitude"].first()
        assert lons["p1"] != lons["p2"]


class TestGenerate:
    def test_table_shape_and_order(self):
        net = Network(DAY, [Mooring(10, 0, depths=[5]), Mooring(-10, 0, depths=[5])])
        t = net.generate()
        assert tuple(t.columns) == OBS_COLUMNS
        assert len(t) == len(net) == 2 * 25 * 2
        assert t["time"].is_monotonic_increasing
        first = t[t["time"] == t["time"].iloc[0]]
        assert first["platform_id"].is_monotonic_increasing

    def test_longitudes_wrapped(self):
        t = Network(DAY, [Mooring(200, 0, depths=[5])]).generate()
        assert (t["longitude"] == -160).all()

    def test_region_clips(self):
        net = Network(
            DAY,
            [Mooring(175, 0, depths=[5]), Mooring(0, 0, depths=[5])],
            region=BoundingBox(170, -170, -10, 10),
        )
        assert set(net.generate()["platform_id"]) == {"mooring-0"}

    def test_window_clips_platform_output(self):
        class Leaky(Platform):
            """Returns samples outside the window; the network drops them."""

            def observe(self, window, trajectory):
                wide = TimeWindow(window.start - pd.Timedelta("1D"), window.end)
                return super().observe(wide, trajectory)

        t = Network(DAY, [Leaky(Stationary(0, 0), Every("6h"), [SST])]).generate()
        assert t["time"].min() == DAY.start

    def test_generate_returns_copy(self):
        net = Network(DAY, [Mooring(0, 0, depths=[5])])
        net.generate().drop(net.generate().index, inplace=True)
        assert len(net.generate()) > 0

    def test_summary(self):
        s = Network(DAY, [Mooring(0, 0, depths=[5])]).summary()
        assert set(s["type"]) == {"MOORING_TEMPERATURE", "MOORING_SALINITY"}
        assert (s["n_obs"] == 25).all()

    def test_trajectories_cached(self):
        net = Network(DAY, [_random_platform("p1")])
        assert net.trajectories()["p1"] is net.trajectories()["p1"]


# --------------------------------------------------------------------------
# obs_seq
# --------------------------------------------------------------------------


def test_dart_time():
    from datetime import datetime

    times = ["1601-01-02T00:00:01", "2020-01-01T06:00:00.9"]
    days, secs = dart_time(np.array(times, dtype="datetime64[ms]"))
    expect = datetime(2020, 1, 1, 6) - datetime(1601, 1, 1)
    assert days.tolist() == [1, expect.days]
    assert secs.tolist() == [1, expect.seconds]  # fractions of a second dropped
    # nanosecond times, as observation tables hold them
    d, s = dart_time(pd.to_datetime(["2020-01-01T06"]).to_numpy())
    assert (d[0], s[0]) == (expect.days, expect.seconds)


def test_obs_seq_round_trip(tmp_path):
    pytest.importorskip("pydartdiags")
    net = Network(
        DAY,
        [Mooring(-140, 0, depths=[10, 100]), Mooring(170, 5, every="6h"),
         _random_platform("p1")],
        seed=4,
    )
    path = tmp_path / "obs_seq.in"
    net.write_obs_seq(path)
    back = read_obs_seq(path)
    orig = net.generate()
    assert len(back) == len(orig)
    key = ["time", "type", "vertical", "latitude"]
    a = orig.sort_values(key, kind="mergesort").reset_index(drop=True)
    b = back.sort_values(key, kind="mergesort").reset_index(drop=True)
    assert (a["time"] == b["time"]).all()
    assert (a["type"] == b["type"]).all()
    assert (a["vert_unit"] == b["vert_unit"]).all()
    assert np.allclose(a["vertical"], b["vertical"])
    assert np.allclose(a["latitude"], b["latitude"])
    assert np.allclose(a["longitude"], b["longitude"])
    assert np.allclose(a["obs_err_var"], b["obs_err_var"])


def test_write_empty_raises(tmp_path):
    net = Network(DAY, [Mooring(0, 0)], region=BoundingBox(10, 20, 10, 20))
    with pytest.raises(ValueError, match="no observations"):
        net.write_obs_seq(tmp_path / "x")
