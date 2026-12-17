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

A `Network` can be passed straight to dartobsgen, which writes one
`obs_seq` per assimilation window and runs `perfect_model_obs` on each:

```python
import datetime
from dartobsgen import (MOM6StateProvider, ObsGenConfig, PerfectModelSource,
                        generate_obs_sequences)

config = ObsGenConfig(
    first_analysis=datetime.datetime(2020, 1, 16, 12),
    end=datetime.datetime(2020, 3, 16, 12),
    assimilation_frequency=datetime.timedelta(days=30),
    lat_min=7, lat_max=10, lon_min=-82, lon_max=-79,
    obs_types=["MOORING_TEMPERATURE", "MOORING_SALINITY"],
    output_dir="obs_out",
)
source = PerfectModelSource(
    pmo_run_dir="/path/to/pmo_run",
    obs_network=network,
    state_provider=MOM6StateProvider("/path/to/run.hist/*.nc", cache_dir="state_cache"),
)
generate_obs_sequences(config, source)
```

This needs dartobsgen with `NetworkProvider` support. See
{doc}`user_guide/concepts` for how observation times are handled.

## Where to go next

- {doc}`user_guide/index`: concepts and how-to guides.
- {doc}`api/index`: the full API reference.
