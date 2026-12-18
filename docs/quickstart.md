# Quickstart

Build a network of two moorings over one day and write it as a DART
`obs_seq` file:

```python
import osselab as ol

window = ol.TimeWindow("2020-01-01", "2020-01-02")
network = ol.Network(
    window,
    [
        ol.Mooring(-79.975, 9.725, depths=[10, 100, 300], every="1h"),
        ol.Mooring(-81.275, 9.625, depths=[10, 100], every="6h"),
    ],
    region=ol.BoundingBox(-82, -79, 7, 10),
    seed=0,
)

table = network.generate()      # one row per observation
print(network.summary())        # counts by platform type and obs type
network.write_obs_seq("obs_seq.in")
```

`obs_seq.in` is a template: every observation has a placeholder value.
DART's `perfect_model_obs` fills in the values from a nature run.

## Running it through `perfect_model_obs`

{func}`~osselab.run_osse` writes one `obs_seq` per assimilation window, with
values from the nature run:

```python
files = ol.run_osse(
    network,
    pmo_run_dir="/path/to/pmo_run",        # perfect_model_obs, input.nml, ...
    assimilation_frequency="1D",
    model_output="/path/to/run.hist/*.nc", # MOM6 output, sliced one state per window
    output_dir="obs_out",
)
```

This needs the `dartobsgen` extra (`pip install "osselab[dartobsgen]"`).
See {doc}`user_guide/running` for what it checks and
{doc}`user_guide/concepts` for how observation times are handled.

## The same thing in YAML

```yaml
# network.yaml
window: {start: 2020-01-01, end: 2020-01-02}
region: {lon: [-82, -79], lat: [7, 10]}
seed: 0
platforms:
  - {type: mooring, lon: -79.975, lat: 9.725, depths: [10, 100, 300], every: 1h}
  - {type: mooring, lon: -81.275, lat: 9.625, depths: [10, 100], every: 6h}
dart:
  pmo_run_dir: /path/to/pmo_run
  assimilation_frequency: 1D
  model_output: /path/to/run.hist/*.nc
  output_dir: obs_out
```

```bash
osselab validate network.yaml              # summary; checks obs types against input.nml
osselab obs-seq network.yaml -o obs_seq.in # one obs_seq for the whole window
osselab run network.yaml                   # one obs_seq per assimilation window
```

See {doc}`user_guide/yaml` for every key.

## Where to go next

- {doc}`gallery/index`: short examples, each downloadable as a notebook.
- {doc}`user_guide/index`: concepts and how-to guides.
- {doc}`api/index`: the full API reference.
