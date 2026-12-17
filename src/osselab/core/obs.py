"""The observation table: the contract between platforms and writers.

An observation table is a plain :class:`pandas.DataFrame` with the columns in
:data:`OBS_COLUMNS`, one row per observation.  The DART columns are named
as in pyDARTdiags' ``ObsSequence.df`` so writing an obs_seq needs no
renaming.  Platforms produce these tables, and writers and plots read them,
so a new platform never needs changes elsewhere.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import numpy as np
import pandas as pd

#: Columns every observation table has, in order.
OBS_COLUMNS: tuple[str, ...] = (
    "time",           # datetime64[ns], UTC
    "longitude",      # degrees, [-180, 180)
    "latitude",       # degrees
    "vertical",       # value in vert_unit
    "vert_unit",      # one of VERT_UNITS
    "type",           # DART obs type name, e.g. "MOORING_TEMPERATURE"
    "obs_err_var",    # observation error variance
    "platform_id",    # unique per platform in a network
    "platform_type",  # e.g. "mooring"
)

#: Columns of a track table: where each platform was, for plots and animations.
TRACK_COLUMNS: tuple[str, ...] = (
    "time",           # datetime64[ns]
    "longitude",      # degrees, [-180, 180)
    "latitude",       # degrees
    "vertical",       # the platform's own vertical position, or NaN
    "active",         # deployed and working
    "phase",          # optional label, e.g. "descending"; None when the motion has none
    "platform_id",
    "platform_type",
)

#: Vertical-unit strings DART understands, as pyDARTdiags spells them.
VERT_UNITS: tuple[str, ...] = (
    "undefined",
    "surface (m)",
    "model level",
    "pressure (Pa)",
    "height (m)",
    "scale height",
)

_OBS_TYPE_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def check_obs_type(obs_type: str) -> str:
    """Return *obs_type* if it looks like a DART obs type name, else raise.

    Only the form is checked (upper case, digits and underscores).  Whether
    a DART build knows the type is a separate question.
    """
    if not isinstance(obs_type, str) or not _OBS_TYPE_RE.match(obs_type):
        raise ValueError(
            f"{obs_type!r} is not a DART obs type name; these are upper case, "
            "e.g. 'MOORING_TEMPERATURE'."
        )
    return obs_type


def check_vert_unit(vert_unit: str) -> str:
    """Return *vert_unit* if DART understands it, else raise."""
    if vert_unit not in VERT_UNITS:
        raise ValueError(
            f"unknown vert_unit {vert_unit!r}; use one of {', '.join(VERT_UNITS)}."
        )
    return vert_unit


def empty_obs_table() -> pd.DataFrame:
    """An observation table with no rows and the right column types."""
    return pd.DataFrame(
        {
            "time": pd.Series([], dtype="datetime64[ns]"),
            "longitude": pd.Series([], dtype=float),
            "latitude": pd.Series([], dtype=float),
            "vertical": pd.Series([], dtype=float),
            "vert_unit": pd.Series([], dtype=object),
            "type": pd.Series([], dtype=object),
            "obs_err_var": pd.Series([], dtype=float),
            "platform_id": pd.Series([], dtype=object),
            "platform_type": pd.Series([], dtype=object),
        }
    )


def validate_obs_table(df: pd.DataFrame) -> None:
    """Raise ``ValueError`` if *df* is not a valid observation table."""
    missing = [c for c in OBS_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"observation table is missing column(s): {missing}")
    if len(df) == 0:
        return
    if not pd.api.types.is_datetime64_any_dtype(df["time"]):
        raise ValueError("observation table 'time' column must be datetime64.")
    bad_units = sorted(set(df["vert_unit"]) - set(VERT_UNITS))
    if bad_units:
        raise ValueError(f"unknown vert_unit value(s): {bad_units}")
    if not np.all(df["obs_err_var"].to_numpy() > 0):
        raise ValueError("every obs_err_var must be positive.")
    lat = df["latitude"].to_numpy()
    if np.any((lat < -90) | (lat > 90)):
        raise ValueError("latitudes must be within [-90, 90].")


def concat_obs_tables(tables: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate observation tables, keeping the column order and types."""
    tables = [t for t in tables if len(t)]
    if not tables:
        return empty_obs_table()
    out = pd.concat([t[list(OBS_COLUMNS)] for t in tables], ignore_index=True)
    return out
