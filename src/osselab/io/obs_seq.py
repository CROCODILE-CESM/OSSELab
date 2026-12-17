"""Read and write DART obs_seq files through pyDARTdiags."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.geo import wrap_lon_180
from ..core.obs import OBS_COLUMNS, validate_obs_table

_DART_EPOCH = np.datetime64("1601-01-01T00:00:00", "s")


def dart_time(times) -> tuple[np.ndarray, np.ndarray]:
    """``(days, seconds)`` since 1601-01-01, DART's Gregorian time.

    Times are truncated to whole seconds, as DART stores them.
    """
    # Convert straight to seconds: 1601 is outside the datetime64[ns] range.
    t = np.asarray(times).astype("datetime64[s]")
    total = (t - _DART_EPOCH).astype(np.int64)
    days, seconds = np.divmod(total, 86400)
    return days, seconds


def write_obs_seq(table: pd.DataFrame, path) -> None:
    """Write an observation table to an ASCII DART obs_seq file.

    The file is a template for ``perfect_model_obs``: each observation has a
    placeholder value of 0.0 and a QC of 0, and ``perfect_model_obs`` fills
    in the values from the model state.  This is the same layout dartobsgen
    writes for each window.

    Parameters
    ----------
    table : pandas.DataFrame
        An observation table (:data:`osselab.core.obs.OBS_COLUMNS`).
    path : str or path-like
        Output file.
    """
    from pydartdiags.obs_sequence.obs_sequence import ObsSequence

    validate_obs_table(table)
    if len(table) == 0:
        raise ValueError("no observations to write.")
    t = table.sort_values("time", kind="mergesort").reset_index(drop=True)
    days, seconds = dart_time(t["time"].to_numpy())
    n = len(t)
    # Column order matters: pyDARTdiags writes each row positionally.
    df = pd.DataFrame(
        {
            "obs_num": 0,
            "observation": np.zeros(n),
            "DART_quality_control": np.zeros(n),
            "linked_list": "",
            "longitude": t["longitude"].to_numpy(dtype=float) % 360.0,
            "latitude": t["latitude"].to_numpy(dtype=float),
            "vertical": t["vertical"].to_numpy(dtype=float),
            "vert_unit": t["vert_unit"].to_numpy(),
            "type": t["type"].to_numpy(),
            "metadata": [[] for _ in range(n)],
            "external_FO": [[] for _ in range(n)],
            "seconds": seconds,
            "days": days,
            "time": t["time"].to_numpy(),
            "obs_err_var": t["obs_err_var"].to_numpy(dtype=float),
        }
    )
    obs_seq = ObsSequence(file=None)
    obs_seq.qc_copie_names = ["DART_quality_control"]
    obs_seq.df = df
    obs_seq.write_obs_seq(str(path))


def read_obs_seq(path) -> pd.DataFrame:
    """Read a DART obs_seq file as an observation table.

    Works for any obs_seq pyDARTdiags can read, including real observations.
    An obs_seq does not record platforms, so ``platform_id`` and
    ``platform_type`` are left empty.
    """
    from pydartdiags.obs_sequence.obs_sequence import ObsSequence

    df = ObsSequence(str(path)).df
    out = pd.DataFrame(
        {
            "time": pd.to_datetime(df["time"]).astype("datetime64[ns]"),
            "longitude": wrap_lon_180(df["longitude"].to_numpy()),
            "latitude": df["latitude"].to_numpy(dtype=float),
            "vertical": df["vertical"].to_numpy(dtype=float),
            "vert_unit": df["vert_unit"].to_numpy(),
            "type": df["type"].to_numpy(),
            "obs_err_var": df["obs_err_var"].to_numpy(dtype=float),
            "platform_id": None,
            "platform_type": None,
        }
    )
    return out[list(OBS_COLUMNS)]
