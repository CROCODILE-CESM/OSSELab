"""Geographic helpers and motion models."""

import numpy as np
import pandas as pd
import pytest

from osselab import (
    AtTimes,
    BalloonAscent,
    RandomDrift,
    Sawtooth,
    Stationary,
    TimeWindow,
    TrackFile,
    WaypointTrack,
)
from osselab.core.geo import (
    EARTH_RADIUS,
    displace,
    gc_distance,
    gc_interpolate,
    unwrap_lon,
)
from osselab.motion import standard_height, standard_pressure

RNG = np.random.default_rng
WEEK = TimeWindow("2020-01-01", "2020-01-08")


def _ts(*values):
    return pd.to_datetime(list(values), format="ISO8601").to_numpy(dtype="datetime64[ns]")


def _hourly(window):
    return pd.date_range(window.start, window.end, freq="1h").to_numpy(dtype="datetime64[ns]")


# --------------------------------------------------------------------------
# geo
# --------------------------------------------------------------------------


class TestGeo:
    def test_distance_quarter_circle(self):
        assert gc_distance(0, 0, 90, 0) == pytest.approx(np.pi / 2 * EARTH_RADIUS)
        assert gc_distance(0, 0, 0, 90) == pytest.approx(np.pi / 2 * EARTH_RADIUS)

    def test_distance_across_dateline(self):
        assert gc_distance(179.5, 0, -179.5, 0) == pytest.approx(gc_distance(0, 0, 1, 0))

    def test_interpolate_midpoint_and_ends(self):
        lon, lat = gc_interpolate(0, 0, 90, 0, [0.0, 0.5, 1.0])
        assert np.allclose(lon, [0, 45, 90]) and np.allclose(lat, 0, atol=1e-12)

    def test_interpolate_great_circle_goes_poleward(self):
        # the great circle between two points on 45N bulges north of 45N
        _, lat = gc_interpolate(-60, 45, 60, 45, 0.5)
        assert lat > 45

    def test_interpolate_across_dateline(self):
        lon, _ = gc_interpolate(179, 0, -179, 0, 0.5)
        assert abs(abs(lon) - 180) < 1e-9

    def test_interpolate_same_point(self):
        lon, lat = gc_interpolate(10, 20, 10, 20, 0.3)
        assert np.isclose(lon, 10) and np.isclose(lat, 20)

    def test_displace(self):
        lon, lat = displace(0.0, 0.0, 0.0, 111194.93)
        assert lat == pytest.approx(1.0, abs=1e-4) and lon == 0
        lon, lat = displace(0.0, 60.0, 55597.46, 0.0)  # 1 deg of lon at 60N
        assert lon == pytest.approx(1.0, abs=1e-4)

    def test_unwrap(self):
        assert unwrap_lon([179, -179, -177]).tolist() == [179, 181, 183]


# --------------------------------------------------------------------------
# WaypointTrack
# --------------------------------------------------------------------------


class TestWaypointTrack:
    def test_moves_at_the_given_speed(self):
        track = WaypointTrack([(-70, 30), (-40, 40)], speed=5.0)
        traj = track.realize(WEEK, RNG(0))
        times = _hourly(WEEK)
        active = traj.active(times)
        lon, lat = traj.positions(times[active])
        hop = gc_distance(lon[:-1], lat[:-1], lon[1:], lat[1:])
        assert np.allclose(hop, 5.0 * 3600, rtol=1e-6)

    def test_ends_at_waypoints_and_inactive_outside(self):
        track = WaypointTrack([(0, 0), (1, 0)], speed=10.0, depart="2020-01-02")
        traj = track.realize(WEEK, RNG(0))
        arrive = pd.Timestamp("2020-01-02") + pd.Timedelta(seconds=track.duration_seconds)
        t = _ts("2020-01-01", "2020-01-02", arrive.isoformat(), "2020-01-07")
        lon, lat = traj.positions(t)
        assert np.allclose(lon, [0, 0, 1, 1]) and np.allclose(lat, 0, atol=1e-12)
        assert traj.active(t).tolist() == [False, True, True, False]

    def test_passes_through_middle_waypoint(self):
        track = WaypointTrack([(0, 0), (1, 0), (1, 1)], speed=10.0)
        traj = track.realize(WEEK, RNG(0))
        t_mid = WEEK.start + pd.Timedelta(seconds=track.cum_seconds[1])
        lon, lat = traj.positions(_ts(t_mid.isoformat()))
        assert np.isclose(lon[0], 1) and np.isclose(lat[0], 0, atol=1e-9)

    def test_loop_returns_to_start(self):
        track = WaypointTrack([(0, 0), (1, 0)], speed=10.0, loop=True)
        traj = track.realize(WEEK, RNG(0))
        period = pd.Timedelta(seconds=track.duration_seconds)
        lon, _ = traj.positions(_ts((WEEK.start + period).isoformat()))
        assert np.isclose(lon[0], 0, atol=1e-9)
        assert traj.active(_ts("2020-01-07")).all()

    def test_validation(self):
        with pytest.raises(ValueError):
            WaypointTrack([(0, 0)], 1.0)
        with pytest.raises(ValueError):
            WaypointTrack([(0, 0), (1, 1)], 0.0)
        with pytest.raises(ValueError):
            WaypointTrack([(0, 0), (1, 95)], 1.0)


# --------------------------------------------------------------------------
# RandomDrift
# --------------------------------------------------------------------------


class TestRandomDrift:
    def test_reproducible_from_rng(self):
        d = RandomDrift(-140, 0)
        a = d.realize(WEEK, RNG(1)).positions(_hourly(WEEK))
        b = d.realize(WEEK, RNG(1)).positions(_hourly(WEEK))
        c = d.realize(WEEK, RNG(2)).positions(_hourly(WEEK))
        assert np.array_equal(a[0], b[0]) and not np.array_equal(a[0], c[0])

    def test_steady_current_no_diffusion(self):
        d = RandomDrift(0, 0, diffusivity=0.0, mean_velocity=(0.1, 0.0))
        traj = d.realize(WEEK, RNG(0))
        lon, lat = traj.positions(_ts("2020-01-01", "2020-01-08"))
        assert gc_distance(lon[0], lat[0], lon[1], lat[1]) == pytest.approx(0.1 * 7 * 86400, rel=1e-3)
        assert np.allclose(lat, 0)

    def test_spread_grows_like_diffusivity(self):
        # many independent floats: mean squared displacement ~ 4 K t for t >> T
        d = RandomDrift(0, 0, diffusivity=1000.0, timescale="1D", dt="3h")
        w = TimeWindow("2020-01-01", "2020-03-01")
        end = _ts("2020-03-01")
        rng = RNG(0)
        msd = np.mean([
            gc_distance(0, 0, *d.realize(w, rng).positions(end)) ** 2 for _ in range(400)
        ])
        t = (w.end - w.start).total_seconds()
        expected = 4 * 1000.0 * (t - 86400.0)  # OU correction for the first timescale
        assert msd == pytest.approx(expected, rel=0.2)

    def test_inactive_before_deployment(self):
        d = RandomDrift(10, 10, start="2020-01-03")
        traj = d.realize(WEEK, RNG(0))
        t = _ts("2020-01-02", "2020-01-03", "2020-01-05")
        assert traj.active(t).tolist() == [False, True, True]
        lon, lat = traj.positions(t[:2])
        assert np.allclose(lon, 10) and np.allclose(lat, 10)

    def test_deployment_after_window(self):
        traj = RandomDrift(0, 0, start="2021-01-01").realize(WEEK, RNG(0))
        assert not traj.active(_hourly(WEEK)).any()

    def test_crosses_dateline_smoothly(self):
        d = RandomDrift(179.9, 0, diffusivity=0.0, mean_velocity=(1.0, 0.0))
        lon, _ = d.realize(WEEK, RNG(0)).positions(_hourly(WEEK))
        assert np.all(np.diff(lon) > 0)  # unwrapped: keeps increasing past 180


# --------------------------------------------------------------------------
# Sawtooth
# --------------------------------------------------------------------------


def test_sawtooth_depths():
    saw = Sawtooth(Stationary(0, 0), max_depth=100.0, min_depth=0.0, vertical_speed=0.1)
    assert saw.period_seconds == 2000.0
    traj = saw.realize(WEEK, RNG(0))
    secs = np.array([0, 500, 1000, 1500, 2000, 2500])
    t = (np.datetime64("2020-01-01", "ns") + secs * np.timedelta64(1, "s")).astype("datetime64[ns]")
    assert np.allclose(traj.vertical(t), [0, 50, 100, 50, 0, 50])
    assert np.allclose(traj.positions(t)[0], 0)
    dense = traj.vertical(_hourly(WEEK))
    assert dense.min() >= 0 and dense.max() <= 100


def test_sawtooth_validation():
    with pytest.raises(ValueError):
        Sawtooth(Stationary(0, 0), max_depth=10, min_depth=20)
    with pytest.raises(TypeError):
        Sawtooth((0, 0), max_depth=10)


# --------------------------------------------------------------------------
# TrackFile
# --------------------------------------------------------------------------


class TestTrackFile:
    def _df(self):
        return pd.DataFrame({
            "time": ["2020-01-02T00:00", "2020-01-02T12:00", "2020-01-03T00:00"],
            "lon": [179.0, -179.0, -178.0],
            "lat": [0.0, 1.0, 2.0],
            "depth": [0.0, 100.0, 50.0],
        })

    def test_interpolates_across_dateline(self):
        traj = TrackFile(self._df(), vertical="depth").realize(WEEK, RNG(0))
        lon, lat = traj.positions(_ts("2020-01-02T06"))
        assert np.isclose(lon[0] % 360, 180.0) and np.isclose(lat[0], 0.5)
        assert np.isclose(traj.vertical(_ts("2020-01-02T18"))[0], 75.0)

    def test_active_span(self):
        traj = TrackFile(self._df()).realize(WEEK, RNG(0))
        t = _ts("2020-01-01", "2020-01-02", "2020-01-03", "2020-01-04")
        assert traj.active(t).tolist() == [False, True, True, False]
        assert traj.vertical(t) is None

    def test_reads_csv(self, tmp_path):
        path = tmp_path / "track.csv"
        self._df().rename(columns={"lon": "x", "lat": "y"}).to_csv(path, index=False)
        traj = TrackFile(path, lon="x", lat="y").realize(WEEK, RNG(0))
        assert np.isclose(traj.positions(_ts("2020-01-03"))[1][0], 2.0)

    def test_errors(self):
        with pytest.raises(ValueError, match="missing column"):
            TrackFile(self._df(), lon="longitude")
        df = self._df()
        df.loc[1, "time"] = df.loc[0, "time"]
        with pytest.raises(ValueError, match="repeated"):
            TrackFile(df)


# --------------------------------------------------------------------------
# BalloonAscent
# --------------------------------------------------------------------------


class TestBalloon:
    def test_standard_atmosphere(self):
        assert standard_height(101325.0) == pytest.approx(0.0, abs=1e-6)
        assert standard_height(50000.0) == pytest.approx(5574, abs=5)
        assert standard_height(22632.06) == pytest.approx(11000, abs=1)
        assert standard_height(1000.0) == pytest.approx(31055, abs=50)
        p = np.array([100000, 70000, 30000, 10000, 3000, 1000.0])
        assert np.allclose(standard_pressure(standard_height(p)), p, rtol=1e-9)

    def test_level_crossings(self):
        b = BalloonAscent(0, 0, AtTimes(["00:00", "12:00"]), ascent_rate=5.0,
                          burst_pressure=5000.0, wind_mean=(10.0, 0.0), wind_std=0.0)
        traj = b.realize(TimeWindow("2020-01-01", "2020-01-01T23"), RNG(0))
        times, lon, lat, p = traj.level_crossings([100000.0, 50000.0, 1000.0])
        assert p.tolist() == [100000.0, 50000.0] * 2  # 10 hPa is above burst
        t_500 = pd.Timedelta(seconds=round(float(standard_height(50000.0)) / 5.0))
        assert times[1] == np.datetime64(pd.Timestamp("2020-01-01") + t_500, "ns")
        assert times[2] > np.datetime64("2020-01-01T12", "ns")
        # drifted east by wind * elapsed, no north drift
        expected_lon, _ = displace(0, 0, 10.0 * t_500.total_seconds(), 0)
        assert np.isclose(lon[1], expected_lon) and np.allclose(lat, 0)

    def test_between_flights_at_site(self):
        b = BalloonAscent(5, 5, AtTimes(["00:00"]))
        traj = b.realize(TimeWindow("2020-01-01", "2020-01-02"), RNG(0))
        lon, lat = traj.positions(_ts("2020-01-01T20"))
        assert np.isclose(lon[0], 5) and np.isclose(lat[0], 5)
        assert np.isclose(traj.vertical(_ts("2020-01-01T20"))[0], 101325.0)
        assert traj.vertical(_ts("2020-01-01T00:30"))[0] < 101325.0

    def test_validation(self):
        with pytest.raises(TypeError):
            BalloonAscent(0, 0, ["00:00"])
        with pytest.raises(ValueError):
            BalloonAscent(0, 0, AtTimes(["00:00"]), burst_pressure=200000.0)
