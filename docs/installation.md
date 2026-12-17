# Installation

## From PyPI

```bash
pip install osselab
```

## From a clone

```bash
git clone https://github.com/CROCODILE-CESM/OSSELab.git
cd OSSELab
pip install .
```

## Optional extras

| Extra | Adds | Needed for |
|---|---|---|
| `dartobsgen` | dartobsgen, f90nml | {func}`~osselab.run_osse`, `osselab run`, checking obs types against `input.nml` |
| `netcdf` | xarray, netCDF4, scipy | land masks ({class}`~osselab.GridMask`), saving tables as `.nc` |
| `parquet` | pyarrow | saving tables as `.parquet` |
| `viz` | matplotlib, plotly | {doc}`plots and animations <user_guide/visualization>` (pyDARTdiags already brings both); `.mp4` also needs ffmpeg |

```bash
pip install "osselab[dartobsgen,netcdf]"
```

## Development install

Install in editable mode with the test and lint tools:

```bash
pip install -e ".[dev]"
pytest
```

## Building the documentation

```bash
pip install -e ".[docs]"
sphinx-build -b html docs docs/_build/html
```

Open `docs/_build/html/index.html` in a browser to view the result.
