"""Save and load observation tables."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..core.obs import OBS_COLUMNS, validate_obs_table

_STRING_COLUMNS = ("vert_unit", "type", "platform_id", "platform_type")


def save_table(table: pd.DataFrame, path, metadata: dict[str, str] | None = None) -> None:
    """Save an observation table; the format comes from the file suffix.

    ``.csv``
        Plain text, readable anywhere.  Metadata goes in a ``.json`` file
        next to it.
    ``.nc``
        netCDF, with metadata as global attributes.  Needs xarray and
        netCDF4.
    ``.parquet``
        Compact and fast.  Metadata goes in the file.  Needs pyarrow.

    Any other suffix is an error.  Use :func:`load_table` to read it back.
    """
    validate_obs_table(table)
    path = Path(path)
    meta = {k: str(v) for k, v in (metadata or {}).items()}
    t = table[list(OBS_COLUMNS)].copy()
    for c in ("platform_id", "platform_type"):
        t[c] = t[c].fillna("").astype(str)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        t.to_csv(path, index=False, date_format="%Y-%m-%dT%H:%M:%S")
        if meta:
            path.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")
    elif suffix == ".nc":
        import xarray as xr

        ds = xr.Dataset({c: ("obs", t[c].to_numpy()) for c in OBS_COLUMNS})
        for c in _STRING_COLUMNS:
            ds[c] = ds[c].astype(str)
        ds.attrs.update(meta)
        ds.to_netcdf(path)
    elif suffix == ".parquet":
        t.attrs = meta
        t.to_parquet(path, index=False)
    else:
        raise ValueError(f"unknown table format {suffix!r}; use .csv, .nc or .parquet.")


def load_table(path) -> pd.DataFrame:
    """Load an observation table saved with :func:`save_table`.

    An obs_seq file (any other suffix, or a name starting with
    ``obs_seq``) is read with :func:`osselab.io.obs_seq.read_obs_seq`.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        t = pd.read_csv(path, dtype={c: str for c in _STRING_COLUMNS}, keep_default_na=False)
        if "time" in t.columns:
            t["time"] = pd.to_datetime(t["time"], format="ISO8601")
    elif suffix == ".nc":
        import xarray as xr

        with xr.open_dataset(path) as ds:
            t = pd.DataFrame({c: ds[c].values for c in OBS_COLUMNS})
    elif suffix == ".parquet":
        t = pd.read_parquet(path)
    else:
        from .obs_seq import read_obs_seq

        return read_obs_seq(path)
    missing = [c for c in OBS_COLUMNS if c not in t.columns]
    if missing:
        raise ValueError(f"{path} is not an observation table; missing {missing}.")
    t = t[list(OBS_COLUMNS)]
    t["time"] = t["time"].astype("datetime64[ns]")
    for c in ("longitude", "latitude", "vertical", "obs_err_var"):
        t[c] = t[c].astype(float)
    for c in _STRING_COLUMNS:
        t[c] = t[c].astype(object)
    for c in ("platform_id", "platform_type"):
        t[c] = t[c].where(t[c] != "", None)
    validate_obs_table(t)
    return t.reset_index(drop=True)
