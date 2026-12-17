"""Platform presets, follow-the-platform instruments, deployment and masks."""

import numpy as np
import pandas as pd
import pytest

import osselab as ol
from osselab import (
    ArgoFloat,
    BoundingBox,
    Glider,
    GridMask,
    Instrument,
    Mooring,
    Network,
    Platform,
    RadiosondeStation,
    Ship,
    Stationary,
    SurfaceDrifter,
    SurfaceStation,
    TimeWindow,
    deploy,
    get_platform,
)
from osselab.core.geo import gc_distance
from osselab.platforms.ocean import ARGO_DEPTHS, NEAR_SURFACE_DEPTH

MONTH = TimeWindow("2020-01-01", "2020-01-31")
RNG = np.random.default_rng


def _by_time(df):
    return df.sort_values(["time", "type", "vertical"], kind="mergesort").reset_index(drop=True)


# --------------------------------------------------------------------------
# Ocean presets
# --------------------------------------------------------------------------


class TestShip:
    def test_underway_at_speed_and_only_while_sailing(self):
        ship = Ship([(-70, 30), (-60, 30)], speed_knots=12, depart="2020-01-05",
                    underway_sensors=[("TEMPERATURE", 0.2)])
        df = ship.sample(MONTH, RNG(0))
        assert df["time"].min() == pd.Timestamp("2020-01-05")
        hours = df["time"].diff().dropna().unique()
        assert (hours == pd.Timedelta("1h")).all()
        hop = gc_distance(df["longitude"].iloc[:-1].to_numpy(), df["latitude"].iloc[:-1].to_numpy(),
                          df["longitude"].iloc[1:].to_numpy(), df["latitude"].iloc[1:].to_numpy())
        assert np.allclose(hop, 12 * 1852.0, rtol=1e-6)
        track = gc_distance(-70, 30, -60, 30)
        assert len(df) == int(track / (12 * 1852.0)) + 1
        assert (df["vertical"] == 5.0).all()

    def test_profiles(self):
        ship = Ship([(-70, 30), (-60, 30)], underway_every=None, profile_every="6h")
        df = ship.sample(MONTH, RNG(0))
        assert set(df["type"]) == {"XBT_TEMPERATURE"}
        per_drop = df.groupby("time").size()
        assert (per_drop == 14).all()
        assert (per_drop.index.to_series().diff().dropna() == pd.Timedelta("6h")).all()

    def test_needs_something_to_sample(self):
        with pytest.raises(ValueError):
            Ship([(0, 0), (1, 1)], underway_every=None)


class TestArgoFloat:
    def test_profiles_every_cycle_from_deployment(self):
        f = ArgoFloat(-30, 20, deploy="2020-01-03", cycle="10D")
        df = f.sample(MONTH, RNG(0))
        times = sorted(df["time"].unique())
        assert times == [pd.Timestamp("2020-01-03"), pd.Timestamp("2020-01-13"),
                         pd.Timestamp("2020-01-23")]
        one = df[df["time"] == times[1]]
        assert one["longitude"].nunique() == 1  # whole profile at one position
        assert sorted(one["vertical"].unique()) == sorted(float(d) for d in ARGO_DEPTHS)
        assert set(one["type"]) == {"FLOAT_TEMPERATURE", "FLOAT_SALINITY"}

    def test_drifts_between_profiles(self):
        df = ArgoFloat(-30, 20, diffusivity=2000.0).sample(MONTH, RNG(0))
        assert df.groupby("time")["longitude"].first().nunique() > 1


class TestGlider:
    def test_samples_follow_the_dive(self):
        g = Glider([(-70, 35), (-69, 35)], max_depth=200.0, every="5min")
        df = g.sample(MONTH, RNG(0))
        temps = df[df["type"] == "GLIDER_TEMPERATURE"]
        assert temps["vertical"].min() >= NEAR_SURFACE_DEPTH
        assert temps["vertical"].max() <= 200.0
        assert temps["vertical"].nunique() > 10  # a different depth each sample
        # one row per sample per sensor: temperature and salinity at the same depth
        sal = df[df["type"] == "GLIDER_SALINITY"]
        assert np.allclose(temps["vertical"].to_numpy(), sal["vertical"].to_numpy())
        # stops at the end of the mission
        mission = gc_distance(-70, 35, -69, 35) / 0.25
        assert temps["time"].max() <= MONTH.start + pd.Timedelta(seconds=mission)


def test_surface_drifter():
    df = SurfaceDrifter(-40, 30, every="6h").sample(MONTH, RNG(0))
    assert len(df) == 30 * 4 + 1
    assert (df["vertical"] == NEAR_SURFACE_DEPTH).all()
    assert (df["vert_unit"] == "height (m)").all()
    assert df["longitude"].nunique() > 1


# --------------------------------------------------------------------------
# Atmosphere presets
# --------------------------------------------------------------------------


class TestRadiosonde:
    def test_levels_times_and_positions(self):
        site = RadiosondeStation(-105, 40, launch_times=["00:00", "12:00"],
                                 levels_hPa=[850, 500, 250], wind_std=5.0)
        df = site.sample(TimeWindow("2020-01-01", "2020-01-02"), RNG(0))
        temps = df[df["type"] == "RADIOSONDE_TEMPERATURE"]
        assert len(temps) == 3 * 3  # launches at 00Z, 12Z, 00Z next day
        assert (df["vert_unit"] == "pressure (Pa)").all()
        first = temps.iloc[:3]
        assert first["vertical"].tolist() == [85000.0, 50000.0, 25000.0]
        assert first["time"].is_monotonic_increasing
        assert first["time"].iloc[0] > pd.Timestamp("2020-01-01")
        assert first["longitude"].nunique() == 3  # drifting with the wind
        assert (df["time"].dt.microsecond == 0).all() and (df["time"].dt.nanosecond == 0).all()

    def test_instruments_must_use_pressure(self):
        with pytest.raises(ValueError, match="pressure"):
            RadiosondeStation(0, 0, instruments=[Instrument("RADIOSONDE_TEMPERATURE",
                                                            "height (m)", [1000], 1.0)])


def test_surface_station():
    df = SurfaceStation(-105, 40, elevation=1600.0, every="3h").sample(
        TimeWindow("2020-01-01", "2020-01-02"), RNG(0))
    assert len(df) == 9 * 3
    assert (df["vert_unit"] == "surface (m)").all() and (df["vertical"] == 1600.0).all()


def test_all_presets_registered():
    for name, cls in [("mooring", Mooring), ("ship", Ship), ("argo_float", ArgoFloat),
                      ("glider", Glider), ("surface_drifter", SurfaceDrifter),
                      ("radiosonde_station", RadiosondeStation),
                      ("surface_station", SurfaceStation)]:
        assert get_platform(name) is cls
    assert len(ol.registered_platforms()) >= 8


# --------------------------------------------------------------------------
# Instruments that follow the platform
# --------------------------------------------------------------------------


def test_follow_instrument_needs_vertical():
    inst = Instrument("GLIDER_TEMPERATURE", "height (m)", None, 0.2)
    p = Platform(Stationary(0, 0), ol.Every("1h"), [inst])
    with pytest.raises(ValueError, match="levels=None"):
        p.sample(MONTH, RNG(0))


# --------------------------------------------------------------------------
# Track consistency: the trajectory goes through every observation
# --------------------------------------------------------------------------


@pytest.mark.parametrize("platform", [
    ArgoFloat(-30, 20),
    SurfaceDrifter(-40, 30),
    Ship([(-70, 30), (-60, 35)], profile_every="12h"),
    Glider([(-70, 35), (-69, 35)]),
])
def test_trajectory_matches_observations(platform):
    net = Network(MONTH, [platform], seed=5)
    obs = net.generate()
    traj = net.trajectories()[net.platform_ids[0]]
    times = obs["time"].to_numpy()
    lon, lat = traj.positions(times)
    assert np.allclose(ol.core.geo.wrap_lon_180(lon), obs["longitude"], atol=1e-9)
    assert np.allclose(lat, obs["latitude"], atol=1e-9)


# --------------------------------------------------------------------------
# Deployment
# --------------------------------------------------------------------------


class TestDeploy:
    REGION = BoundingBox(170, -170, -10, 10)  # crosses the dateline

    def test_random_in_region(self):
        floats = deploy.random_in_region(ArgoFloat, self.REGION, 200, seed=1, cycle="5D")
        assert len(floats) == 200
        assert [f.platform_id for f in floats[:2]] == ["argo_float-0", "argo_float-1"]
        lon = np.array([f.motion.lon for f in floats])
        lat = np.array([f.motion.lat for f in floats])
        assert self.REGION.contains(lon, lat).all()
        assert (lon > 0).any() and (lon < 0).any()  # both sides of the dateline
        assert floats[0].schedule.interval == pd.Timedelta("5D")

    def test_random_is_seeded(self):
        a = deploy.random_in_region(Mooring, self.REGION, 5, seed=3)
        b = deploy.random_in_region(Mooring, self.REGION, 5, seed=3)
        c = deploy.random_in_region(Mooring, self.REGION, 5, seed=4)
        pos = lambda ps: [(p.motion.lon, p.motion.lat) for p in ps]
        assert pos(a) == pos(b) != pos(c)

    def test_random_uniform_by_area(self):
        box = BoundingBox(0, 10, 0, 80)
        moorings = deploy.random_in_region(Mooring, box, 4000, seed=0)
        lat = np.array([m.motion.lat for m in moorings])
        # area fraction below 30N of a 0-80N band is sin30/sin80
        assert np.mean(lat < 30) == pytest.approx(np.sin(np.pi / 6) / np.sin(np.deg2rad(80)), abs=0.03)

    def test_accept_mask(self):
        east = lambda lon, lat: np.asarray(lon) < 0
        ms = deploy.random_in_region(Mooring, self.REGION, 20, seed=0, accept=east)
        assert all(m.motion.lon < 0 for m in ms)
        with pytest.raises(RuntimeError):
            deploy.random_in_region(Mooring, self.REGION, 5, accept=lambda lo, la: lo > 1000,
                                    max_tries=3)

    def test_regular_grid(self):
        ms = deploy.regular_grid(Mooring, BoundingBox(0, 10, 0, 4), 5, 2, id_prefix="m")
        assert sorted((m.motion.lon, m.motion.lat) for m in ms) == [
            (2.5, 1.0), (2.5, 3.0), (7.5, 1.0), (7.5, 3.0)
        ]
        assert ms[0].platform_id == "m-0"

    def test_at_positions_and_network(self):
        ms = deploy.at_positions(Mooring, [(0, 0), (1, 1)], depths=[10])
        net = Network(TimeWindow("2020-01-01", "2020-01-01T01"), ms)
        assert net.platform_ids == ("mooring-0", "mooring-1")


# --------------------------------------------------------------------------
# GridMask and region intersection
# --------------------------------------------------------------------------


def _grid():
    lon, lat = np.meshgrid(np.arange(0.5, 10, 1.0), np.arange(0.5, 5, 1.0))
    wet = lon > 5  # land in the west half
    return lon, lat, wet


class TestGridMask:
    @pytest.mark.parametrize("use_scipy", [True, False])
    def test_nearest_cell(self, use_scipy):
        if use_scipy:
            pytest.importorskip("scipy")
        mask = GridMask(*_grid())
        if not use_scipy:
            mask._tree = None
        lon = np.array([7.2, 2.2, 5.6, 7.0, 25.0, 7.0])
        lat = np.array([2.0, 2.0, 2.0, -0.3, 2.0, -3.0])
        # wet, land, wet (nearest centre 5.5), just past the edge, far east, far south
        assert mask.contains(lon, lat).tolist() == [True, False, True, True, False, False]

    def test_intersection(self):
        region = BoundingBox(0, 8, 0, 5) & GridMask(*_grid())
        assert region.contains([7.0, 9.0, 2.0], [2.0, 2.0, 2.0]).tolist() == [True, False, False]

    def test_network_drops_land_obs(self):
        ocean = GridMask(*_grid())
        net = Network(TimeWindow("2020-01-01", "2020-01-02"),
                      [Mooring(7, 2, depths=[1]), Mooring(2, 2, depths=[1])], region=ocean)
        assert set(net.generate()["platform_id"]) == {"mooring-0"}

    def test_from_netcdf(self, tmp_path):
        xr = pytest.importorskip("xarray")
        pytest.importorskip("netCDF4")
        lon, lat, wet = _grid()
        path = tmp_path / "static.nc"
        xr.Dataset({"geolon": (("y", "x"), lon), "geolat": (("y", "x"), lat),
                    "wet": (("y", "x"), wet.astype(float))}).to_netcdf(path)
        mask = GridMask.from_netcdf(path)
        assert mask.contains([7.0, 2.0], [2.0, 2.0]).tolist() == [True, False]

    def test_validation(self):
        with pytest.raises(ValueError):
            GridMask(np.zeros(3), np.zeros(3), np.zeros(3))
