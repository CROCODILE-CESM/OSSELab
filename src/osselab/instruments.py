"""Instruments: what each sample records."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .core.obs import check_obs_type, check_vert_unit


@dataclass(frozen=True, init=False)
class Instrument:
    """One DART obs type, measured at fixed levels or wherever the platform is.

    With ``levels`` given, each sample produces one observation per level,
    all at the sample's time and position (a mooring's sensors, an Argo
    profile).  With ``levels=None`` the instrument records one observation
    per sample at the platform's own vertical position (a glider's
    sensors, which see a different depth at every sample).  A sensor package
    that measures several quantities (a CTD's temperature and salinity) is
    several instruments.

    Parameters
    ----------
    obs_type : str
        DART obs type name, e.g. ``"MOORING_TEMPERATURE"``.
    vert_unit : str
        DART vertical unit: ``"height (m)"``, ``"pressure (Pa)"``,
        ``"surface (m)"``, ``"model level"``, ``"scale height"`` or
        ``"undefined"``.
    levels : float, iterable of float, or None
        Vertical coordinate of each level, in ``vert_unit``; ``None`` to
        record at the platform's vertical position.
    error_std : float
        Observation error standard deviation, in the units of the observed
        quantity.  The obs_seq stores its square, the error variance.
    """

    obs_type: str
    vert_unit: str
    levels: tuple[float, ...] | None
    error_std: float

    def __init__(self, obs_type: str, vert_unit: str, levels, error_std: float):
        check_obs_type(obs_type)
        check_vert_unit(vert_unit)
        if levels is not None:
            if np.isscalar(levels):
                levels = (levels,)
            levels = tuple(float(v) for v in levels)
            if not levels:
                raise ValueError(
                    f"{obs_type}: at least one level is needed (or levels=None "
                    "to record at the platform's vertical position)."
                )
        if not error_std > 0:
            raise ValueError(f"{obs_type}: error_std must be positive; got {error_std}.")
        object.__setattr__(self, "obs_type", obs_type)
        object.__setattr__(self, "vert_unit", vert_unit)
        object.__setattr__(self, "levels", levels)
        object.__setattr__(self, "error_std", float(error_std))

    @property
    def error_var(self) -> float:
        return self.error_std**2

    @property
    def follows_platform(self) -> bool:
        """True when the instrument records at the platform's vertical position."""
        return self.levels is None

    def observe(self, times: np.ndarray, lon: np.ndarray, lat: np.ndarray,
                vertical: np.ndarray | None = None) -> pd.DataFrame:
        """Observation rows for samples at *times* and positions *lon*, *lat*.

        For fixed levels, rows are ordered by sample, then by level, and
        *vertical* is ignored.  For an instrument that follows the platform,
        *vertical* (the platform's vertical position at each sample) is
        required.  The platform columns are left for the platform to fill in.
        """
        if self.follows_platform:
            if vertical is None:
                raise ValueError(
                    f"{self.obs_type} has levels=None, so it records at the "
                    "platform's vertical position, but this platform's motion "
                    "has none.  Give the instrument levels."
                )
            return self.observe_points(times, lon, lat, vertical)
        n_lev = len(self.levels)
        return self.observe_points(
            np.repeat(np.asarray(times, dtype="datetime64[ns]"), n_lev),
            np.repeat(np.asarray(lon, dtype=float), n_lev),
            np.repeat(np.asarray(lat, dtype=float), n_lev),
            np.tile(np.asarray(self.levels), len(times)),
        )

    def observe_points(self, times, lon, lat, vertical) -> pd.DataFrame:
        """One observation per point: each with its own time, position and vertical."""
        n = len(times)
        return pd.DataFrame(
            {
                "time": np.asarray(times, dtype="datetime64[ns]"),
                "longitude": np.asarray(lon, dtype=float),
                "latitude": np.asarray(lat, dtype=float),
                "vertical": np.asarray(vertical, dtype=float),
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
