"""Schedules, instruments, motion, platforms and the registry."""

import numpy as np
import pandas as pd
import pytest

from osselab import (
    AtTimes,
    Every,
    Instrument,
    Mooring,
    Platform,
    Stationary,
    TimeWindow,
    get_platform,
    profile,
    register_platform,
)
from osselab.core.obs import OBS_COLUMNS
from osselab.platforms.base import _REGISTRY

DAY = TimeWindow("2020-01-01", "2020-01-02")


def _ts(values):
    return pd.to_datetime(values, format="ISO8601").to_numpy(dtype="datetime64[ns]")


# --------------------------------------------------------------------------
# Schedules
# --------------------------------------------------------------------------


class TestEvery:
    def test_hourly_includes_both_ends(self):
        times = Every("1h").times(DAY)
        assert len(times) == 25
        assert times[0] == np.datetime64("2020-01-01T00", "ns")
        assert times[-1] == np.datetime64("2020-01-02T00", "ns")
        assert times.dtype == np.dtype("datetime64[ns]")

    def test_anchor_before_window_keeps_the_clock(self):
        # anchored on the half hour: samples at :30, not at the window start
        times = Every("1h", anchor="2019-06-01T00:30").times(DAY)
        assert times[0] == np.datetime64("2020-01-01T00:30", "ns")
        assert len(times) == 24

    def test_anchor_after_window_start(self):
        times = Every("6h", anchor="2020-01-01T15").times(DAY)
        assert times.tolist() == _ts(
            ["2020-01-01T03", "2020-01-01T09", "2020-01-01T15", "2020-01-01T21"]
        ).tolist()

    def test_interval_longer_than_window(self):
        times = Every("3D", anchor="2020-01-01T12").times(DAY)
        assert times.tolist() == _ts(["2020-01-01T12"]).tolist()
        assert len(Every("3D", anchor="2019-12-31T01").times(DAY)) == 0

    def test_bad_interval(self):
        with pytest.raises(ValueError):
            Every("0h")
        with pytest.raises(ValueError):
            Every("-1h")


class TestAtTimes:
    def test_daily_times(self):
        w = TimeWindow("2020-01-01T06", "2020-01-03T06")
        times = AtTimes(["00:00", "12:00"]).times(w)
        assert times.tolist() == _ts(
            ["2020-01-01T12", "2020-01-02T00", "2020-01-02T12", "2020-01-03T00"]
        ).tolist()

    def test_duplicates_and_order(self):
        s = AtTimes(["12:00", "00:00", "12:00"])
        assert len(s.times_of_day) == 2
        assert repr(s) == "AtTimes(['00:00', '12:00'])"

    def test_bad_time_of_day(self):
        with pytest.raises(ValueError):
            AtTimes(["24:00"])
        with pytest.raises(ValueError):
            AtTimes([])


# --------------------------------------------------------------------------
# Instruments and motion
# --------------------------------------------------------------------------


class TestInstrument:
    def test_rows_per_sample_and_level(self):
        inst = Instrument("MOORING_TEMPERATURE", "height (m)", [10, 50, 100], 0.2)
        times = _ts(["2020-01-01T00", "2020-01-01T01"])
        df = inst.observe(times, np.array([1.0, 2.0]), np.array([3.0, 4.0]))
        assert len(df) == 6
        assert df["vertical"].tolist() == [10, 50, 100, 10, 50, 100]
        assert df["longitude"].tolist() == [1, 1, 1, 2, 2, 2]
        assert df["time"].iloc[3] == pd.Timestamp("2020-01-01T01")
        assert np.allclose(df["obs_err_var"], 0.04)

    def test_scalar_level(self):
        inst = Instrument("SATELLITE_BLENDED_SST", "surface (m)", 0.0, 0.3)
        assert inst.levels == (0.0,)

    @pytest.mark.parametrize(
        "kwargs, match",
        [
            ({"obs_type": "temp"}, "obs type"),
            ({"vert_unit": "depth (m)"}, "vert_unit"),
            ({"levels": []}, "level"),
            ({"error_std": 0.0}, "error_std"),
        ],
    )
    def test_validation(self, kwargs, match):
        args = {"obs_type": "MOORING_TEMPERATURE", "vert_unit": "height (m)",
                    "levels": [10], "error_std": 0.2}
        args.update(kwargs)
        with pytest.raises(ValueError, match=match):
            Instrument(**args)

    def test_profile_helper(self):
        insts = profile([("CTD_TEMPERATURE", 0.1), ("CTD_SALINITY", 1e-4)], [5, 10])
        assert [i.obs_type for i in insts] == ["CTD_TEMPERATURE", "CTD_SALINITY"]
        assert all(i.levels == (5.0, 10.0) and i.vert_unit == "height (m)" for i in insts)


def test_stationary_positions():
    m = Stationary(-140.0, 2.0)
    traj = m.realize(DAY, np.random.default_rng(0))
    lon, lat = traj.positions(_ts(["2020-01-01", "2020-01-01T05"]))
    assert lon.tolist() == [-140.0, -140.0]
    assert lat.tolist() == [2.0, 2.0]
    with pytest.raises(ValueError):
        Stationary(0, 91)


# --------------------------------------------------------------------------
# Platforms
# --------------------------------------------------------------------------


class TestMooring:
    def test_default_sensors(self):
        df = Mooring(-140, 0).sample(DAY, np.random.default_rng(0))
        assert tuple(df.columns) == OBS_COLUMNS
        # 25 hourly samples x 5 depths x 2 sensors
        assert len(df) == 25 * 5 * 2
        assert set(df["type"]) == {"MOORING_TEMPERATURE", "MOORING_SALINITY"}
        assert (df["platform_type"] == "mooring").all()
        assert (df["longitude"] == -140).all() and (df["latitude"] == 0).all()

    def test_custom_sensors_and_interval(self):
        m = Mooring(0, 0, depths=[1, 2], every="6h",
                    sensors=[("MOORING_U_CURRENT_COMPONENT", 0.05)])
        df = m.sample(DAY, np.random.default_rng(0))
        assert len(df) == 5 * 2
        assert (df["type"] == "MOORING_U_CURRENT_COMPONENT").all()
        assert np.allclose(df["obs_err_var"], 0.0025)

    def test_instruments_override(self):
        inst = Instrument("MOORING_PRESSURE", "height (m)", 500, 10.0)
        df = Mooring(0, 0, instruments=[inst]).sample(DAY, np.random.default_rng(0))
        assert set(df["type"]) == {"MOORING_PRESSURE"}


class TestPlatform:
    def test_composed_platform(self):
        p = Platform(
            motion=Stationary(10, 20),
            schedule=AtTimes(["00:00", "12:00"]),
            instruments=[Instrument("RADIOSONDE_TEMPERATURE", "pressure (Pa)",
                                    [85000, 50000], 1.0)],
            platform_id="site-a",
        )
        df = p.sample(DAY, np.random.default_rng(0))
        assert len(df) == 3 * 2
        assert (df["platform_id"] == "site-a").all()
        assert (df["platform_type"] == "custom").all()

    def test_type_checks(self):
        inst = Instrument("MOORING_TEMPERATURE", "height (m)", 10, 0.2)
        with pytest.raises(TypeError):
            Platform(motion=(0, 0), schedule=Every("1h"), instruments=[inst])
        with pytest.raises(TypeError):
            Platform(motion=Stationary(0, 0), schedule="1h", instruments=[inst])
        with pytest.raises(ValueError):
            Platform(motion=Stationary(0, 0), schedule=Every("1h"), instruments=[])
        with pytest.raises(TypeError):
            Platform(motion=Stationary(0, 0), schedule=Every("1h"), instruments=["CTD"])

    def test_empty_schedule_gives_empty_table(self):
        p = Mooring(0, 0, every="10D", anchor="2019-12-25")
        df = p.sample(DAY, np.random.default_rng(0))
        assert len(df) == 0
        assert tuple(df.columns) == OBS_COLUMNS


class TestRegistry:
    def test_builtins_registered(self):
        assert get_platform("mooring") is Mooring
        assert get_platform("custom") is Platform

    def test_unknown_name_lists_known(self):
        with pytest.raises(KeyError, match="mooring"):
            get_platform("submarine")

    def test_register_user_platform(self):
        try:

            @register_platform("test_buoy")
            class Buoy(Mooring):
                pass

            assert get_platform("test_buoy") is Buoy
            df = Buoy(0, 0, depths=[1]).sample(DAY, np.random.default_rng(0))
            assert (df["platform_type"] == "test_buoy").all()

            with pytest.raises(ValueError, match="already registered"):

                @register_platform("test_buoy")
                class Other(Mooring):
                    pass

        finally:
            _REGISTRY.pop("test_buoy", None)
