"""Colours and markers for platform types.

A platform type not listed here gets the next unused colour, so new and
user-defined platforms are drawn without any setup.  Pass ``styles=`` to
any plot to override: ``{"glider": {"color": "black", "marker": "v"}}``.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

#: Default style for each built-in platform type.
DEFAULT_STYLES: dict[str, dict[str, str]] = {
    "mooring": {"color": "#1f77b4", "marker": "s"},
    "argo_float": {"color": "#ff7f0e", "marker": "o"},
    "surface_drifter": {"color": "#2ca02c", "marker": "o"},
    "glider": {"color": "#d62728", "marker": "^"},
    "ship": {"color": "#9467bd", "marker": "D"},
    "radiosonde_station": {"color": "#8c564b", "marker": "*"},
    "surface_station": {"color": "#e377c2", "marker": "P"},
    "custom": {"color": "#7f7f7f", "marker": "X"},
}

_SPARE_COLORS = ("#bcbd22", "#17becf", "#393b79", "#637939", "#8c6d31", "#843c39",
                 "#7b4173", "#3182bd", "#e6550d", "#31a354")
_NONE = "(none)"


def styles_for(platform_types: Iterable, overrides: dict | None = None) -> dict[str, dict]:
    """A style for each platform type; missing types (``None``) are ``"(none)"``."""
    out: dict[str, dict] = {}
    spare = iter(_SPARE_COLORS * 10)
    for pt in sorted({_NONE if pd.isna(pt) else str(pt) for pt in platform_types}):
        style = dict(DEFAULT_STYLES.get(pt) or {"color": next(spare), "marker": "o"})
        style.update((overrides or {}).get(pt, {}))
        out[pt] = style
    return out


def type_key(series):
    """Platform types as style keys: missing values become ``"(none)"``."""
    return series.fillna(_NONE).astype(str)
