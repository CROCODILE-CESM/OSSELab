# Working with DART and dartobsgen

{func}`~osselab.run_osse` covers the usual case (see {doc}`running`). This
page covers:

- what the `perfect_model_obs` run directory needs;
- how windows line up with model output;
- using dartobsgen directly;
- comparing a design with real observations;
- what to do when values come back missing.

## The run directory

`pmo_run_dir` is the directory you would use to run `perfect_model_obs` by
hand. It holds:

- the compiled `perfect_model_obs`;
- `input.nml`, with a `perfect_model_obs_nml` block. dartobsgen changes
  only the obs_seq file names and the window's time bounds in it.
- every file `input.nml` names. For MOM6 these are `template_file`,
  `static_file` and `ocean_geometry` from `model_nml`, plus
  `input_state_files` when no model output is given.

dartobsgen checks these files before any window runs and lists every
missing file, each with the namelist entry that names it.

Two settings in `input.nml` matter to OSSELab:

**`obs_kind_nml`.** Every obs type in the network must be listed in
`assimilate_these_obs_types` or `evaluate_these_obs_types`. Otherwise
`perfect_model_obs` writes a missing value for it. `osselab validate` and
`run_osse` both check this. Listing a type under `evaluate_` is enough.

```fortran
&obs_kind_nml
   assimilate_these_obs_types = 'FLOAT_TEMPERATURE', 'FLOAT_SALINITY'
   evaluate_these_obs_types   = 'GLIDER_TEMPERATURE', 'DRIFTER_TEMPERATURE'
/
```

**The model's vertical coordinate.** DART's MOM6 interface accepts only
`height (m)`, as depth in metres, positive down. It stops with an error on
any other vertical type. The ocean presets follow this, and use
`NEAR_SURFACE_DEPTH` (1 m) for surface sensors. Salinity is in kg/kg, so
35 psu is 0.035 and a 0.1 psu error is `1.0e-4`.

## Windows and model output

Window *k* is `(T_k - freq/2, T_k + freq/2]`, with analysis times
`T_k = first_analysis + k * freq`. An observation on a boundary belongs to
the earlier window.

With MOM6 output (`model_output`), each window uses the earliest model
state inside it, and every observation in the window takes that state's
time. Analysis times should therefore sit on the model output times.
`run_osse` sets them that way by default. With daily output and
`assimilation_frequency: 1D`, times move by at most 12 hours. With monthly
output they move by up to 15 days. To see the collapse, animate with
`snap_to_windows=True` (see {doc}`visualization`).

{func}`osselab.run.coverage_report` counts the observations that fall in
no window, or in a window with no model state. `run_osse` logs a warning
when there are any.

## Using dartobsgen directly

Every OSSELab network (a {class}`~osselab.Network` or a
{class}`~osselab.TableNetwork`) implements dartobsgen's `NetworkProvider`
protocol. You can therefore hand it to `PerfectModelSource` yourself, for
example to use a different state provider or to share one configuration
with other dartobsgen sources:

```python
import datetime
from dartobsgen import (MOM6StateProvider, ObsGenConfig, PerfectModelSource,
                        generate_obs_sequences, state_vars_from_nml)

config = ObsGenConfig(
    first_analysis=datetime.datetime(2020, 1, 16, 12),   # on a model output time
    end=datetime.datetime(2020, 3, 16, 12),
    assimilation_frequency=datetime.timedelta(days=30),
    lat_min=-90, lat_max=90, lon_min=-180, lon_max=180,  # the network is already clipped
    obs_types=network.obs_types(),
    output_dir="obs_out",
)
source = PerfectModelSource(
    pmo_run_dir="/path/to/pmo_run",
    obs_network=network,
    state_provider=MOM6StateProvider(
        "/path/to/run.hist/*.nc", cache_dir="state_cache",
        required_vars=state_vars_from_nml("/path/to/pmo_run/input.nml"),
    ),
)
files = generate_obs_sequences(config, source, max_workers=4)
```

dartobsgen asks the network for each window's observations with
`entries_for_window`. With a model state, the network logs how far it
moves the observation times, on the `osselab.network` logger at INFO
level.

### Parallel windows

With `max_workers` above 1, the network is pickled and sent to worker
processes. On macOS and Windows those processes start fresh and import
every class they unpickle, so platforms you write must live in an
importable module or in a file listed under `imports:` in the YAML. They
must not be defined only in a notebook or in an unguarded script. See
{doc}`custom_platforms`.

## Comparing with real observations

{class}`~osselab.TableNetwork` turns any `obs_seq` file into a network. To
compare a planned design with what was really observed, run both through
the same nature run:

```python
real = osselab.TableNetwork.load("obs_seq.crocolake.2020-01-16-43200.out")
osselab.run_osse(real, "/path/to/pmo_run", "30D", model_output=..., output_dir="real")
osselab.run_osse(design, "/path/to/pmo_run", "30D", model_output=..., output_dir="design")
```

You can also plot both with the same functions:

```python
viz.plot_coverage(real)
viz.plot_coverage(design)
```

## Troubleshooting

| What you see | Likely cause | What to do |
|---|---|---|
| Every value of one obs type is `-888888`, QC 1000 | The type is not in `obs_kind_nml` | Add it to `evaluate_these_obs_types` |
| Profile values missing at depth only | The level is below the sea floor | Use shallower `depths`, or accept the gaps |
| Values missing near the coast | DART's interpolation reaches a land cell | Use the model's mask in `region.mask`. Some gaps within a cell of the coast remain. |
| Values missing for platforms at the domain edge | Outside, or too close to, a regional domain's edge | Shrink the region's box a little inside the domain |
| Every value is missing | Observations are outside the model domain, or longitudes or vertical units are wrong | Check `viz.plot_map` against the domain; for MOM6, use `height (m)` |
| `perfect_model_obs` stops with an error about the vertical type | A vertical unit the model does not support | MOM6 needs `height (m)` |
| Fewer files than windows | Some windows have no model state, or no observations | Read the `run_osse` warning; check `first_analysis`, `end` and the model output times |
| *All obs in sequence are before first_obs* | A model state sits exactly on a window's lower edge | Put `first_analysis` on the model output times (the default) |

On the panama example (a 3° by 3° MOM6 domain with monthly output), every
mooring, glider, XBT and CTD observation had a value. Argo floats on the
shelf lost between half and two thirds of their values at 100 m and below
(22 to 34 of 76 kept at each level). Floats that drifted to the northern
edge of the domain lost every level.
