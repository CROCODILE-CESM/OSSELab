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
├── core/                # TimeWindow, Region/BoundingBox, observation table
├── motion/              # Motion, Trajectory, Stationary
├── schedule.py          # Every, AtTimes
├── instruments.py       # Instrument, profile()
├── platforms/           # Platform, registry, Mooring
├── network.py           # Network (also a dartobsgen NetworkProvider)
└── io/obs_seq.py        # read/write DART obs_seq via pyDARTdiags
```

```{toctree}
:maxdepth: 2
:hidden:

installation
quickstart
user_guide/index
api/index
```
