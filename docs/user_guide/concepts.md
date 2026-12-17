# Concepts

## A platform is motion, a schedule and instruments

Every platform, built-in or your own, is made of three parts:

| Part | Question it answers | Examples |
|---|---|---|
| {py:class}`~osselab.Motion` | Where is the platform at time *t*? | {py:class}`~osselab.Stationary`, {py:class}`~osselab.WaypointTrack`, {py:class}`~osselab.RandomDrift`, {py:class}`~osselab.Sawtooth`, {py:class}`~osselab.TrackFile`, {py:class}`~osselab.BalloonAscent` |
| {py:class}`~osselab.Schedule` | When does it sample? | {py:class}`~osselab.Every`, {py:class}`~osselab.AtTimes` |
| {py:class}`~osselab.Instrument` | What does each sample record? | a DART obs type at one or more levels, with an error |

Each sample produces one observation per instrument per level; an
instrument with `levels=None` instead records one observation at the
platform's own depth or pressure. Built-in platforms (see
{doc}`platforms`) are these three parts with sensible defaults. A one-off platform can be assembled directly:

```python
import osselab as ol

site = ol.Platform(
    motion=ol.Stationary(-79.5, 9.0),
    schedule=ol.AtTimes(["00:00", "12:00"]),
    instruments=[
        ol.Instrument("RADIOSONDE_TEMPERATURE", "pressure (Pa)",
                      [85000, 70000, 50000], error_std=1.0),
    ],
    platform_id="sonde-site",
)
```

A reusable preset is a subclass registered by name:

```python
@ol.register_platform("tide_gauge")
class TideGauge(ol.Platform):
    ...
```

### Motion and trajectories

A `Motion` describes how a platform moves. Its `realize(window, rng)` method
draws one concrete path, a {py:class}`~osselab.Trajectory`, which can then
be asked for positions at any times, for its vertical position if it has
one, and whether the platform is active (samples at inactive times are
dropped). A random path is drawn once, so the observations and the tracks
drawn by {doc}`plots and animations <visualization>` always agree.

## The observation table

A network's {py:meth}`~osselab.Network.generate` returns a
`pandas.DataFrame` with one row per observation and the columns `time`,
`longitude`, `latitude`, `vertical`, `vert_unit`, `type`, `obs_err_var`,
`platform_id` and `platform_type`. The DART columns use pyDARTdiags'
names. Longitudes are in [-180, 180).

`vert_unit` is one of DART's vertical units: `"height (m)"`,
`"pressure (Pa)"`, `"surface (m)"`, `"model level"`, `"scale height"` or
`"undefined"`. For MOM6, ocean depths are written as `"height (m)"` in
metres, positive down. Salinity in DART's MOM6 interface is in kg/kg, so
salinity errors are too: 0.1 psu is `1e-4`.

## Seeds and platform ids

Each platform has its own random generator, derived from the network's
`seed` and the platform's id. Adding or removing a platform leaves the
others' observations unchanged. Platforms without an id are given one,
`"<platform_type>-<n>"`, numbered in order within each type; give ids
explicitly when the order might change.

## Observation times and assimilation windows

A network keeps every observation's true time. When it is handed to
dartobsgen, each assimilation window `(date0, date1]` gets the observations
whose times fall inside it.

With a model-state provider (for MOM6, for example), `perfect_model_obs`
cannot advance the model, so every observation in a window is moved to the
state's valid time. Positions are unchanged; only the times collapse. The
size of the shift is logged on the `osselab.network` logger:

```python
import logging
logging.basicConfig(level=logging.INFO)
```

```text
osselab.network: window (2020-01-01 12:00:00, 2020-01-31 12:00:00]: 540 obs moved
to state time 2020-01-16 12:00:00; time shift max 15 days 00:00:00, mean 7 days 12:00:00
```

Choose the model output frequency and assimilation window with this in mind:
daily states shift times by at most 12 hours, monthly states by up to
15 days.
