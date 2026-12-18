# OSSELab

OSSELab provides tools for running Observing System Simulation Experiments
(OSSEs) with [DART](https://docs.dart.ucar.edu/en/latest/).

::::{grid} 1 1 2 2
:gutter: 3

:::{grid-item-card} {octicon}`rocket` Quickstart
:link: quickstart
:link-type: doc

Install OSSELab and run your first example.
:::

:::{grid-item-card} {octicon}`book` User guide
:link: user_guide/index
:link-type: doc

Concepts and how-to guides.
:::

:::{grid-item-card} {octicon}`image` Examples
:link: gallery/index
:link-type: doc

Short examples to run or download as notebooks.
:::

:::{grid-item-card} {octicon}`code` API reference
:link: api/index
:link-type: doc

Every public class and function.
:::

::::

## Package structure

```text
src/osselab/
├── __init__.py          # public API
├── core/                # TimeWindow, regions and masks, geo helpers, observation table
├── motion/              # Stationary, WaypointTrack, RandomDrift, Sawtooth, TrackFile, BalloonAscent
├── schedule.py          # Every, AtTimes
├── instruments.py       # Instrument, profile()
├── platforms/           # Platform, registry, ocean and atmosphere presets
├── deploy.py            # random_in_region, regular_grid, at_positions
├── network.py           # Network, TableNetwork (both dartobsgen NetworkProviders)
├── io/                  # obs_seq read/write, table save/load, YAML config
├── run.py               # run_osse: perfect_model_obs through dartobsgen
├── viz/                 # maps, sections, counts, coverage, animations (matplotlib, plotly)
├── data/                # small example files (a land mask) for the examples and tests
└── cli.py               # the osselab command
```

```{toctree}
:maxdepth: 2
:hidden:

installation
quickstart
user_guide/index
gallery/index
api/index
```
