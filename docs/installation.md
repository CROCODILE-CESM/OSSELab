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
