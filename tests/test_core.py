"""TimeWindow, BoundingBox, longitude helpers and the observation table."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from osselab import BoundingBox, TimeWindow
from osselab.core.geo import wrap_lon_180, wrap_lon_360
from osselab.core.obs import (
    OBS_COLUMNS,
    VERT_UNITS,
    check_obs_type,
    empty_obs_table,
    validate_obs_table,
)

# --------------------------------------------------------------------------
# TimeWindow
# --------------------------------------------------------------------------


class TestTimeWindow:
    def test_accepts_strings_and_datetimes(self):
        w1 = TimeWindow("2020-01-16T12", "2020-04-15T12")
        w2 = TimeWindow(datetime(2020, 1, 16, 12), np.datetime64("2020-04-15T12"))
        assert w1 == w2
        assert w1.duration == pd.Timedelta(days=90)

    def test_end_must_follow_start(self):
        with pytest.raises(ValueError, match="must be after start"):
            TimeWindow("2020-01-02", "2020-01-01")
        with pytest.raises(ValueError, match="must be after start"):
            TimeWindow("2020-01-01", "2020-01-01")

    def test_timezone_aware_converted_to_naive_utc(self):
        w = TimeWindow(
            datetime(2020, 1, 1, 6, tzinfo=timezone.utc), "2020-01-02"
        )
        assert w.start.tzinfo is None
        assert w.start == pd.Timestamp("2020-01-01T06")

    def test_contains_includes_both_ends(self):
        w = TimeWindow("2020-01-01", "2020-01-02")
        times = pd.to_datetime(
            ["2019-12-31T23:59", "2020-01-01", "2020-01-01T12", "2020-01-02",
             "2020-01-02T00:00:01"], format="ISO8601"
        ).to_numpy()
        assert w.contains(times).tolist() == [False, True, True, True, False]


# --------------------------------------------------------------------------
# BoundingBox
# --------------------------------------------------------------------------


class TestBoundingBox:
    def test_plain_box(self):
        box = BoundingBox(-80, -40, 20, 50)
        assert box.contains([-60, -90, -60, -60], [30, 30, 10, 50]).tolist() == [
            True, False, False, True
        ]

    def test_accepts_0_360_longitudes(self):
        box = BoundingBox(280, 320, 20, 50)  # same as -80..-40
        assert box.contains([-60, 300, 270], [30, 30, 30]).tolist() == [True, True, False]

    def test_dateline_crossing(self):
        box = BoundingBox(170, -170, -10, 10)
        lons = [175, -175, 180, -180, 165, -165, 0]
        assert box.contains(lons, [0] * len(lons)).tolist() == [
            True, True, True, True, False, False, False
        ]

    def test_global(self):
        for lo, hi in [(-180, 180), (0, 360)]:
            box = BoundingBox(lo, hi, -90, 90)
            lons = np.linspace(-180, 360, 37)
            assert box.contains(lons, np.zeros_like(lons)).all()

    def test_edges_are_inside(self):
        box = BoundingBox(-80, -40, 20, 50)
        assert box.contains([-80, -40], [20, 50]).all()

    def test_bad_latitudes(self):
        with pytest.raises(ValueError):
            BoundingBox(0, 10, 20, 10)
        with pytest.raises(ValueError):
            BoundingBox(0, 10, -95, 10)


def test_wrap_lon():
    lon = np.array([-180, -1, 0, 179.5, 180, 359, 360, 540])
    assert wrap_lon_180(lon).tolist() == [-180, -1, 0, 179.5, -180, -1, 0, -180]
    assert wrap_lon_360(lon).tolist() == [180, 359, 0, 179.5, 180, 359, 0, 180]


# --------------------------------------------------------------------------
# Observation table
# --------------------------------------------------------------------------


def test_vert_units_match_pydartdiags():
    obs_sequence = pytest.importorskip("pydartdiags.obs_sequence.obs_sequence")
    assert set(VERT_UNITS) == set(obs_sequence.ObsSequence.vert.values())


def test_empty_table_is_valid():
    t = empty_obs_table()
    assert tuple(t.columns) == OBS_COLUMNS
    validate_obs_table(t)


@pytest.mark.parametrize("name", ["MOORING_TEMPERATURE", "TEMPERATURE", "GPSRO_REFRACTIVITY"])
def test_check_obs_type_accepts(name):
    assert check_obs_type(name) == name


@pytest.mark.parametrize("name", ["mooring_temperature", "", "1ABC", "MOORING TEMP", None])
def test_check_obs_type_rejects(name):
    with pytest.raises(ValueError):
        check_obs_type(name)


def _table(**overrides):
    row = {
        "time": pd.Timestamp("2020-01-01"), "longitude": 0.0, "latitude": 0.0, "vertical": 10.0,
        "vert_unit": "height (m)", "type": "MOORING_TEMPERATURE", "obs_err_var": 0.04,
        "platform_id": "m", "platform_type": "mooring",
    }
    row.update(overrides)
    return pd.DataFrame([row])


def test_validate_catches_problems():
    validate_obs_table(_table())
    with pytest.raises(ValueError, match="missing column"):
        validate_obs_table(_table().drop(columns="vertical"))
    with pytest.raises(ValueError, match="vert_unit"):
        validate_obs_table(_table(vert_unit="depth (m)"))
    with pytest.raises(ValueError, match="positive"):
        validate_obs_table(_table(obs_err_var=0.0))
    with pytest.raises(ValueError, match="latitudes"):
        validate_obs_table(_table(latitude=91.0))
