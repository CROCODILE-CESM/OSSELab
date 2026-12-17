# Writing your own platform

A platform is a motion, a schedule and instruments (see {doc}`concepts`).
There are four ways to make one, from the least code to the most:

| You have | Do this |
|---|---|
| A one-off platform built from existing parts | Build a {class}`~osselab.Platform` directly |
| A recorded or planned track | Use {class}`~osselab.TrackFile` as the motion |
| A platform you will use many times | Subclass `Platform` and register it |
| A new way of moving or sampling | Write a {class}`~osselab.Motion` or a {class}`~osselab.Schedule` |

The examples on this page are in `docs/examples/my_platforms.py` in the
OSSELab repository. The test suite runs this file.

## From existing parts

```python
import osselab as ol

site = ol.Platform(
    motion=ol.Stationary(-79.5, 9.0),
    schedule=ol.Every("30min"),
    instruments=[ol.Instrument("MOORING_TEMPERATURE", "height (m)", [5, 20], error_std=0.05)],
    platform_id="buoy-1",
)
```

In YAML this is a `type: custom` entry (see {doc}`yaml`).

## From a track file

A CSV with time, longitude and latitude columns, and optionally a vertical
column, is a motion. The platform is active between the file's first and
last times, and positions are interpolated between rows:

```text
time,lon,lat,depth
2020-01-05T00:00,-80.10,9.40,5
2020-01-05T06:00,-80.05,9.42,120
```

```python
auv = ol.Platform(
    motion=ol.TrackFile("auv_mission.csv", vertical="depth"),
    schedule=ol.Every("10min"),
    instruments=[ol.Instrument("GLIDER_TEMPERATURE", "height (m)", None, 0.05)],
    platform_id="auv-1",
)
```

`levels=None` makes the instrument record at the platform's own depth,
which here comes from the file.

## A new motion

A motion has two parts:

- a {class}`~osselab.Motion` holds the settings;
- its `realize(window, rng)` method draws one concrete path, a
  {class}`~osselab.Trajectory`.

This one circles a station, as a wave glider holding position does:

```{literalinclude} ../examples/my_platforms.py
:language: python
:pyobject: Circuit
```

```{literalinclude} ../examples/my_platforms.py
:language: python
:pyobject: _CircuitTrajectory
```

A trajectory must implement `positions(times)`, which returns `(lon, lat)`
arrays in degrees. It can also override these, which have defaults:

| Method | Default | Override when |
|---|---|---|
| `vertical(times)` | `None` | The platform has its own depth or pressure, so instruments with `levels=None` can follow it |
| `active(times)` | always `True` | The platform is deployed late, finishes, or pauses. Samples at inactive times are dropped. |
| `phase(times)` | `None` | You want plots to label what it is doing, e.g. `"descending"` |

Rules that keep networks reproducible and consistent:

- **Draw all randomness in `realize`, from `rng`.** Each platform gets its
  own generator from the network's seed and its id. A trajectory must give
  the same answer every time it is asked, because the observations and
  the plotted tracks query it separately.
- **Work on arrays.** `times` is a `datetime64[ns]` array, and each method
  returns one value per time.
- **Times can be anywhere in the window**, not only at sample times:
  animations ask for frame times.

## A new schedule

A schedule returns the sample times inside a window, both ends included,
in ascending order, as `datetime64[ns]`. This one samples in bursts to
save battery:

```{literalinclude} ../examples/my_platforms.py
:language: python
:pyobject: Bursts
```

## A reusable preset

Subclass `Platform`, set up the parts in `__init__`, and register the class
with a name. The name becomes the `platform_type` column and the YAML
`type:`:

```{literalinclude} ../examples/my_platforms.py
:language: python
:pyobject: WaveGlider
```

Give every preset a `platform_id=None` argument and pass it on. Name its
position arguments `lon` and `lat`, so `deploy` (in Python and in YAML) can
place fleets of it.

### Sampling in more than one pattern

`Platform.observe` samples every instrument at every scheduled time. When
a platform does more than that, override `observe`. For example, this
mooring has a fixed sensor plus a daily winched profile. Call
`observe_with` once for each pattern, and pass the parts to `_finish`,
which fills in the platform columns:

```{literalinclude} ../examples/my_platforms.py
:language: python
:pyobject: ProfilingMooring
```

The built-in {class}`~osselab.Ship` (underway sensors plus profiles) and
{class}`~osselab.RadiosondeStation` (one observation where the balloon
crosses each level) work the same way.

## Using your platforms

In Python, import the module and use the classes:

```python
import my_platforms

network = ol.Network(window, [my_platforms.WaveGlider(-80.0, 9.0, platform_id="wg-1")])
```

In YAML, list the file under `imports:`, which loads it before the
platforms are read. The path is relative to the YAML file. The command
line works the same way:

```yaml
imports: [my_platforms.py]
window: {start: 2020-01-01, end: 2020-01-31}
platforms:
  - {type: wave_glider, lon: -80.0, lat: 9.0, radius: 1000}
  - {type: profiling_mooring, deploy: {at: [[-80.5, 8.5], [-79.8, 9.2]]}}
```

`imports:` also accepts module names, for platforms in an installed
package.

Keep your platforms in a module like this, not in a notebook cell or an
unguarded script. Parallel runs (`max_workers` above 1) send the network
to worker processes, which must be able to import your classes again.

## Checking a new platform

Look at it before running it through DART:

```python
from osselab import viz

viz.plot_map(network)                  # where it goes and samples
viz.plot_section(network, "wg-1")      # when and at what depth
network.summary()                      # what it measures
```

Then check that every obs type it produces is in `obs_kind_nml` with
`osselab validate`.
