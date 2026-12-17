"""Instruments: what each sample records."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .core.obs import check_obs_type, check_vert_unit


@dataclass(frozen=True, init=False)
class Instrument:
    """One DART obs type, measured at one or more vertical levels.

    Each sample a platform takes produces one observation per level.  A
    sensor package that measures several quantities (a CTD's temperature
    and salinity) is several instruments.

    Parameters
    ----------
    obs_type : str
        DART obs type name, e.g. ``"MOORING_TEMPERATURE"``.
    vert_unit : str
        DART vertical unit: ``"height (m)"``, ``"pressure (Pa)"``,
        ``"surface (m)"``, ``"model level"``, ``"scale height"`` or
        ``"undefined"``.
    levels : float or iterable of float
        Vertical coordinate of each level, in ``vert_unit``.
    error_std : float
        Observation error standard deviation, in the units of the observed
        quantity.  The obs_seq stores its square, the error variance.
    """

    obs_type: str
    vert_unit: str
    levels: tuple[float, ...]
    error_std: float

    def __init__(self, obs_type: str, vert_unit: str, levels, error_std: float):
        check_obs_type(obs_type)
        check_vert_unit(vert_unit)
        if np.isscalar(levels):
            levels = (levels,)
        levels = tuple(float(v) for v in levels)
        if not levels:
            raise ValueError(f"{obs_type}: at least one level is needed.")
        if not error_std > 0:
            raise ValueError(f"{obs_type}: error_std must be positive; got {error_std}.")
        object.__setattr__(self, "obs_type", obs_type)
        object.__setattr__(self, "vert_unit", vert_unit)
        object.__setattr__(self, "levels", levels)
        object.__setattr__(self, "error_std", float(error_std))

    @property
    def error_var(self) -> float:
        return self.error_std**2

    def observe(self, times: np.ndarray, lon: np.ndarray, lat: np.ndarray) -> pd.DataFrame:
        """Observation rows for samples at *times* and positions *lon*, *lat*.

        Rows are ordered by sample, then by level.  The platform columns are
        left for the platform to fill in.
        """
        n_lev = len(self.levels)
        n = len(times) * n_lev
        return pd.DataFrame(
            {
                "time": np.repeat(np.asarray(times, dtype="datetime64[ns]"), n_lev),
                "longitude": np.repeat(np.asarray(lon, dtype=float), n_lev),
                "latitude": np.repeat(np.asarray(lat, dtype=float), n_lev),
                "vertical": np.tile(np.asarray(self.levels), len(times)),
                "vert_unit": np.full(n, self.vert_unit, dtype=object),
                "type": np.full(n, self.obs_type, dtype=object),
                "obs_err_var": np.full(n, self.error_var),
            }
        )


def profile(obs_types: Iterable[tuple[str, float]], depths, vert_unit="height (m)"):
    """Instruments for several obs types measured at the same depths.

    Parameters
    ----------
    obs_types : iterable of (str, float)
        ``(obs_type, error_std)`` pairs.
    depths : iterable of float
        Levels shared by every instrument.
    vert_unit : str
        Defaults to ``"height (m)"`` with depths in metres, positive down,
        as in dartobsgen's MOM6 example.  Check the convention your DART
        model interface expects.

    Returns
    -------
    list[Instrument]
    """
    return [Instrument(t, vert_unit, depths, err) for t, err in obs_types]
