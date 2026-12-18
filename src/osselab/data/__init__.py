"""Small data files for examples and tests.

==================== ======================================================
``panama_static.nc`` Land/ocean mask of a 60x60 MOM6 domain off Panama
                     (lon -82 to -79, lat 7 to 10): ``wet``, ``geolon``,
                     ``geolat``.  Read it with
                     :meth:`GridMask.from_netcdf <osselab.GridMask.from_netcdf>`.
==================== ======================================================
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path

__all__ = ["example_data_files", "get_example_data"]


def example_data_files() -> list[str]:
    """Names of the example data files."""
    return sorted(
        p.name for p in resources.files(__name__).iterdir()
        if p.is_file() and not p.name.endswith((".py", ".pyc"))
    )


def get_example_data(name: str) -> Path:
    """The path of an example data file, e.g. ``get_example_data("panama_static.nc")``."""
    path = Path(str(resources.files(__name__) / name))
    if not path.is_file():
        raise FileNotFoundError(
            f"no example data file {name!r}; available: {', '.join(example_data_files())}"
        )
    return path
