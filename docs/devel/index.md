# Developer guide

Contributions to OSSELab are welcome! This page provides information for developers of OSSELab,
including how to setup your development environment and how to build the documentation and examples
locally. 


## Setting Up Your Development Environment


For developers of OSSELab, we recommend installing OSSELab as a local project in "editable" mode.
This allows you to make changes to the code and see the changes reflected in your environment without
having to reinstall the package.

To set up your development environment, follow these steps:

1. Create a Virtual Environment:

   ```
   python3 -m venv osselab-env 
   source osselab-env /bin/activate 
   ```

2. Clone the Repository:

   ```
   git clone https://github.com/CROCODILE-CESM/OSSELab.git
   cd OSSELab
   ```

3. Install the Package in Editable Mode with development and documentation dependencies:


   ```
   pip install -e "./OSSELab[viz,netcdf,docs,dev]"
   ```

   OSSELab is now installed in your virtual environment in editable mode.


> Note dartobsgen is required to run pmo, and needs the network-provider branch. 


## Building the Documentation Locally

The documentation is built using Sphinx, written in markdown, and can be found in the docs
directory. The API guide is built directly from docstrings in the python code, using Sphinx autodoc.

You can build the documentation locally with the following commands:


```
cd OSSELab/docs
python -m sphinx -b html . _build/html
```

To view the documentation open:

```
_build/html/gallery/index.html
```

## Creating Examples

We use `Sphinx-Gallery <https://sphinx-gallery.github.io/stable/index.html>`_ to create 
examples for the documentation. The examples are in the ``OSSELab/examples`` directory.
To create a new example, create a new Python file called ``plot_example_name.py`` 
in the appropriate subdirectory. The example will be run when the documentation is built.
For details on structuring your Sphinx-Gallery files take a look at the 
`Sphinx-Gallery syntax <https://sphinx-gallery.github.io/stable/syntax.html>`_.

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