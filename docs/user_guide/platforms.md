# Platforms

## Built-in platforms

| Platform | `platform_type` | Moves by | Samples | Default obs types |
|---|---|---|---|---|
| {py:class}`~osselab.Mooring` | `mooring` | stays put | every `every`, at fixed depths | `MOORING_TEMPERATURE`, `MOORING_SALINITY` |
| {py:class}`~osselab.ArgoFloat` | `argo_float` | random drift | a profile at deployment and every `cycle` | `FLOAT_TEMPERATURE`, `FLOAT_SALINITY` |
| {py:class}`~osselab.SurfaceDrifter` | `surface_drifter` | random drift | every `every`, near the surface | `DRIFTER_TEMPERATURE` |
| {py:class}`~osselab.Glider` | `glider` | sawtooth along waypoints | every `every`, at the glider's depth | `GLIDER_TEMPERATURE`, `GLIDER_SALINITY` |
| {py:class}`~osselab.Ship` | `ship` | great circles between waypoints | underway every `underway_every`; optional profiles every `profile_every` | `TEMPERATURE`, `SALINITY` underway; `XBT_TEMPERATURE` profiles |
| {py:class}`~osselab.RadiosondeStation` | `radiosonde_station` | balloons rising and drifting | each pressure level as the balloon passes it | `RADIOSONDE_TEMPERATURE`, `RADIOSONDE_U/V_WIND_COMPONENT` |
| {py:class}`~osselab.SurfaceStation` | `surface_station` | stays put | every `every` | `LAND_SFC_TEMPERATURE`, `LAND_SFC_U/V_WIND_COMPONENT` |

Every preset takes `sensors`, a list of `(obs_type, error_std)` pairs, to
change what it measures, and most take `instruments` for full control. The
default errors are placeholders, not instrument specifications.

```python
import osselab as ol

ship = ol.Ship(
    [(-81.2, 9.65), (-79.3, 9.85)], speed_knots=10, depart="2020-01-05",
    underway_sensors=[("TEMPERATURE", 0.1)], profile_every="3h",
)
glider = ol.Glider([(-80.0, 9.7), (-80.4, 9.65)], max_depth=500, depart="2020-01-03")
sonde = ol.RadiosondeStation(-79.5, 9.0, launch_times=["00:00", "12:00"])
```

A platform samples only while it is active: a ship between departure and
arrival, a float or drifter after deployment, a glider until the end of its
mission (unless `loop=True`).

### Ocean depths and DART's MOM6 interface

Ocean presets write depths as `vert_unit="height (m)"`, in metres, positive
down. DART's MOM6 interface accepts no other vertical type (it stops with an
error), so near-surface measurements use a shallow depth,
`osselab.platforms.ocean.NEAR_SURFACE_DEPTH` (1 m), not `"surface (m)"`.
Salinity is in kg/kg, so a 0.1 psu error is `1e-4`.

### Obs types and `obs_kind_nml`

`perfect_model_obs` only computes values for obs types listed in the
`obs_kind_nml` of its `input.nml`. Every other type gets a missing value
(`-888888`) and QC 1000. Check that every type in your network
(`network.summary()`) is listed there.

## Building your own

A one-off platform is a {py:class}`~osselab.Platform` assembled from a
motion, a schedule and instruments:

```python
auv = ol.Platform(
    motion=ol.TrackFile("auv_mission.csv", vertical="depth"),
    schedule=ol.Every("10min"),
    instruments=[ol.Instrument("GLIDER_TEMPERATURE", "height (m)", None, 0.05)],
    platform_id="auv-1",
)
```

The motions are {py:class}`~osselab.Stationary`,
{py:class}`~osselab.WaypointTrack`, {py:class}`~osselab.RandomDrift`,
{py:class}`~osselab.Sawtooth`, {py:class}`~osselab.TrackFile` and
{py:class}`~osselab.BalloonAscent`. An instrument with `levels=None`
records at the platform's own depth or pressure, so it needs a motion that
has one (`Sawtooth`, `TrackFile` with a `vertical` column, `BalloonAscent`).

For a reusable preset, subclass `Platform` and register it. Override
`observe` when the samples are not simply every instrument at every
scheduled time (see `Ship` and `RadiosondeStation` for examples).

## Deploying many platforms

{py:mod}`osselab.deploy` places many platforms at once. Positions come from
their own seed, separate from the network's:

```python
region = ol.BoundingBox(-82, -79, 7, 10)
floats = ol.deploy.random_in_region(ol.ArgoFloat, region, 20, seed=1, cycle="5D")
moorings = ol.deploy.regular_grid(ol.Mooring, region, dlon=1.0, dlat=1.0, depths=[10, 100])
sites = ol.deploy.at_positions(ol.SurfaceStation, [(-79.5, 9.0), (-80.1, 8.4)])
```

## Keeping observations in the ocean

Random drift knows nothing about land, and a random deployment can land on
it; observations over land come back from `perfect_model_obs` as missing
values. Use the model's wet mask:

```python
ocean = ol.GridMask.from_netcdf("mom6.static.nc")          # wet, geolon, geolat
region = ol.BoundingBox(-82, -79, 7, 10) & ocean

floats = ol.deploy.random_in_region(ol.ArgoFloat, ol.BoundingBox(-82, -79, 7, 10), 20,
                                    accept=ocean.contains)
network = ol.Network(window, floats, region=region)        # drops obs over land
```

{py:class}`~osselab.GridMask` uses the nearest grid cell, so a point within
a cell of the coast can still give a missing value where DART's
interpolation reaches a land cell.
