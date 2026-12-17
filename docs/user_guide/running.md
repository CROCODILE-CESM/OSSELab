# Running, saving and the command line

## From a network to values: `run_osse`

OSSELab decides where and when observations are taken. DART's
`perfect_model_obs` gives them values from a nature run.
{func}`~osselab.run_osse` connects the two through dartobsgen. It writes
one `obs_seq` file per assimilation window:

```python
files = osselab.run_osse(
    network,
    pmo_run_dir="/path/to/pmo_run",
    assimilation_frequency="1D",
    model_output="/path/to/run.hist/*.nc",
    output_dir="obs_out",
)
```

`pmo_run_dir` holds `perfect_model_obs`, its `input.nml` and every file the
namelist names. With `model_output`, dartobsgen's `MOM6StateProvider` cuts
one model state per window. Every observation in a window is then given
that state's time, because `perfect_model_obs` cannot advance MOM6 (see
{doc}`concepts`). For any other model, pass a dartobsgen `state_provider`.

By default the analysis times are the model output times that overlap the
network's window. With no model output, windows are laid end to end from
the start of the network's window. Give `first_analysis` and `end` to
choose the times yourself.

### What `run_osse` checks first

Two mistakes otherwise fail silently:

**Obs types missing from `obs_kind_nml`.** `perfect_model_obs` computes
values only for the types in `assimilate_these_obs_types` or
`evaluate_these_obs_types` of `input.nml`. Every other type gets a missing
value (`-888888`, QC 1000). `run_osse` raises
{class}`~osselab.run.ObsKindError` and names the missing types. Add them
to `evaluate_these_obs_types`, change the platforms' sensors, or turn the
check off with `check_obs_kinds=False`.

**Observations outside every window.** Observations before the first
window, after the last, or in a window with no model state are never
written. `run_osse` logs a warning that counts them. Use
{func}`~osselab.run.coverage_report` to count them yourself.

Some observations still come back missing, for example those below the sea
floor. See {doc}`dart` for setting up the run directory, using dartobsgen
directly, and troubleshooting.

## Saving and loading a network

```python
network.save("network.nc")              # or .csv, .parquet
table = osselab.load_table("network.nc")
```

The format comes from the suffix:

| Suffix | Notes |
|---|---|
| `.csv` | Readable anywhere. Metadata (seed, window, version) goes in a `.json` file next to it. |
| `.nc` | netCDF, with metadata as global attributes. Needs the `netcdf` extra. |
| `.parquet` | Compact and fast. Needs the `parquet` extra. |

`load_table` reads any other file as a DART `obs_seq`.

### Running a saved table, or real observation locations

{class}`~osselab.TableNetwork` turns any observation table back into a
network. It can be saved, written, or run exactly like a
{class}`~osselab.Network`:

```python
saved = osselab.TableNetwork.load("network.nc")
osselab.run_osse(saved, ...)

# The places and times of a real observation file, with synthetic values:
real = osselab.TableNetwork.load("obs_seq.crocolake.out")
osselab.run_osse(real, ...)
```

## Command line

```text
osselab [-v] validate CONFIG              summary, and check obs types against input.nml
osselab [-v] build    CONFIG -o FILE      save the network table (.csv, .nc, .parquet)
osselab [-v] obs-seq  CONFIG -o FILE      one obs_seq for the whole window
osselab [-v] run      CONFIG [-j N]       one obs_seq per window, through perfect_model_obs
osselab [-v] plot     CONFIG -o FILE      map of tracks and observations
osselab [-v] animate  CONFIG -o FILE      .gif, .mp4 or interactive .html (see Plots and animations)
```

`CONFIG` is a YAML file (see {doc}`yaml`). `-v` logs progress, including how
far observation times move to the model state times. `-j` overrides the
config's `max_workers`. The command exits with status 1 and prints
`error: ...` when the configuration or the run fails.

```text
$ osselab validate panama.yaml
2545 observations from 11 platform(s), 2020-01-02 00:00:00 to 2020-03-31 00:00:00
  argo_float           FLOAT_SALINITY                       532
  argo_float           FLOAT_TEMPERATURE                    532
  ...
all obs types are listed in /path/to/pmo_run/input.nml
```
