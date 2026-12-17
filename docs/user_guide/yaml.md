# YAML configuration

A YAML file describes a network, and optionally how to run it through
DART. It maps one to one onto the Python API: each platform entry names a
platform `type`, and its other keys are that class's arguments.

```python
cfg = osselab.load_config("network.yaml")
cfg.network          # an osselab.Network
cfg.dart             # the dart: section, or None
cfg.run()            # same as `osselab run network.yaml`
```

Relative paths are taken relative to the YAML file's folder. Times are
anything pandas reads (`2020-01-16T12`, `2020-01-16 12:00`), and intervals
are pandas strings (`1h`, `30min`, `5D`).

## Top level

| Key | Required | Meaning |
|---|---|---|
| `imports` | no | `.py` files or module names that register your own platforms (see {doc}`custom_platforms`). Loaded first. |
| `window` | yes | `{start, end}`. Both ends are included. |
| `region` | no | Observations outside it are dropped. See below. |
| `seed` | no | Seed for every random draw (default 0). |
| `platforms` | yes | A list of platform entries. |
| `dart` | no | How to run the network through `perfect_model_obs`. |

## `region`

```yaml
region:
  lon: [-82, -79]                # west, east; may cross the dateline
  lat: [7, 10]
  mask:                          # optional land mask
    nc: ocean_static.nc
    var: wet                     # defaults shown
    lon: geolon
    lat: geolat
```

With both a box and a mask, the region is the ocean part of the box. A
point counts as ocean when the nearest grid cell is wet.

## Platforms

Each entry has a `type` and that platform's arguments:

| `type` | Class | Arguments |
|---|---|---|
| `mooring` | {class}`~osselab.Mooring` | `lon, lat, depths, every, sensors, anchor` |
| `argo_float` | {class}`~osselab.ArgoFloat` | `lon, lat, deploy, cycle, depths, sensors, diffusivity, timescale, mean_velocity` |
| `surface_drifter` | {class}`~osselab.SurfaceDrifter` | `lon, lat, deploy, every, depth, sensors, diffusivity, timescale, mean_velocity` |
| `glider` | {class}`~osselab.Glider` | `waypoints, speed, depart, loop, max_depth, min_depth, vertical_speed, every, sensors` |
| `ship` | {class}`~osselab.Ship` | `waypoints, speed_knots, depart, loop, underway_every, underway_sensors, underway_depth, profile_every, profile_sensors, profile_depths` |
| `radiosonde_station` | {class}`~osselab.RadiosondeStation` | `lon, lat, launch_times, levels_hPa, sensors, ascent_rate, burst_hPa, wind_mean, wind_std` |
| `surface_station` | {class}`~osselab.SurfaceStation` | `lon, lat, elevation, every, sensors, anchor` |
| `custom` | {class}`~osselab.Platform` | `motion, schedule, instruments, platform_id` (see below) |

Every type also takes `platform_id`. Platforms you register with
{func}`~osselab.register_platform` are available under their registered
name, once their module is listed under `imports:`.

`sensors`, `underway_sensors` and `profile_sensors` map DART obs types to
error standard deviations. Write them as a mapping or as a list of pairs:

```yaml
sensors: {FLOAT_TEMPERATURE: 0.02, FLOAT_SALINITY: 1.0e-5}
sensors: [[FLOAT_TEMPERATURE, 0.02], [FLOAT_SALINITY, 1.0e-5]]
```

`instruments` replaces `depths` and `sensors` entirely; each instrument is
written as in the custom platform below.

```yaml
platforms:
  - {type: mooring, lon: -79.975, lat: 9.725, depths: [10, 100, 300], every: 1h}
  - type: ship
    waypoints: [[-81.2, 9.65], [-79.3, 9.85]]
    speed_knots: 10
    underway_sensors: {CTD_TEMPERATURE: 0.2, CTD_SALINITY: 1.0e-4}
    profile_every: 3h
  - {type: argo_float, lon: -80.5, lat: 8.0, deploy: 2020-01-05, cycle: 5D}
```

### Fleets: `deploy`

A `deploy:` *mapping* turns one entry into a fleet of identical platforms at
different positions. Use it with the types that take `lon` and `lat`.

```yaml
- type: argo_float
  cycle: 5D
  deploy: {random_in_region: 20, seed: 1}      # 20 at random, uniform by area
- type: mooring
  deploy: {grid: {dlon: 0.5, dlat: 0.5}}       # one per grid cell centre
- type: surface_station
  deploy: {at: [[-80.1, 8.9], [-79.6, 9.2]]}   # at given positions
```

| `deploy` key | Meaning |
|---|---|
| `random_in_region: n`, `seed` | `n` platforms at random positions. `seed` fixes the positions independently of the network seed. |
| `grid: {dlon, dlat}` | One platform at the centre of each grid cell covering the region. |
| `at: [[lon, lat], ...]` | One platform at each position. |
| `region: {lon, lat}` | Deploy in this box instead of the top-level `region`. |
| `ocean_only` | Keep only positions the land mask calls ocean. Defaults to true when `region.mask` is set. |
| `id_prefix` | Platform ids are `<id_prefix>-<n>`; the default prefix is the type. |

`deploy` given as a time (not a mapping) is not a fleet: it is
`ArgoFloat`'s and `SurfaceDrifter`'s deployment-time argument.

### Custom platforms

`type: custom` builds a platform from a motion, a schedule and
instruments (see {doc}`concepts`):

```yaml
- type: custom
  platform_id: auv-1
  motion: {type: track_file, path: auv.csv, vertical: depth}
  schedule: {every: 10min}
  instruments:
    - {obs_type: GLIDER_TEMPERATURE, vert_unit: height (m), levels: null, error_std: 0.05}
```

`motion` takes a `type` and that class's arguments:

| `type` | Class | Notes |
|---|---|---|
| `stationary` | {class}`~osselab.Stationary` | |
| `waypoint_track` | {class}`~osselab.WaypointTrack` | `speed` in m/s, or `speed_knots` |
| `random_drift` | {class}`~osselab.RandomDrift` | |
| `sawtooth` | {class}`~osselab.Sawtooth` | `horizontal` is another motion mapping |
| `track_file` | {class}`~osselab.TrackFile` | `path` to a CSV; `time`, `lon`, `lat`, `vertical` name its columns |
| `balloon_ascent` | {class}`~osselab.BalloonAscent` | `launches` is a schedule mapping |

`schedule` is `{every: <interval>, anchor: <time>}` or
`{at_times: ["00:00", "12:00"]}`.

Each instrument needs all four keys. `levels: null` records at the
platform's own vertical position (a glider's depth, a balloon's
pressure); a list records at each of those levels.

## `dart`

How `osselab run` and {meth}`OSSEConfig.run <osselab.io.config.OSSEConfig.run>`
call {func}`~osselab.run_osse`; see {doc}`running`.

| Key | Required | Meaning |
|---|---|---|
| `pmo_run_dir` | yes | Folder with `perfect_model_obs`, `input.nml` and the files it names. |
| `assimilation_frequency` | yes | Window width and spacing, e.g. `1D`. |
| `model_output` | no | MOM6 output file or glob, sliced into one state per window. |
| `output_dir` | no | Where obs_seq files go (default `obs_out`). |
| `state_cache` | no | Where single-time states go (default `<output_dir>/state_cache`). |
| `first_analysis`, `end` | no | First and last analysis times. |
| `output_prefix` | no | Output file prefix (default `obs_seq`). |
| `max_workers` | no | Parallel windows (default 1; `null` for all CPUs). |
| `check_obs_kinds` | no | Fail early when `input.nml` does not list an obs type (default true). |

## Errors

Mistakes are reported with where they are, for example:

```text
error: platforms[2] (mooring): Mooring.__init__() got an unexpected keyword argument 'colour'
```
