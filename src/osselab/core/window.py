"""The time span a network covers."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def to_timestamp(value) -> pd.Timestamp:
    """Return *value* as a timezone-naive UTC :class:`pandas.Timestamp`.

    Accepts anything :class:`pandas.Timestamp` does: a ``datetime``, a
    ``numpy.datetime64`` or an ISO string such as ``"2020-01-16T12"``.  A
    timezone-aware value is converted to UTC and the timezone dropped, since
    DART times carry no timezone.
    """
    ts = pd.Timestamp(value)
    if ts is pd.NaT:
        raise ValueError(f"not a valid time: {value!r}")
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC").tz_localize(None)
    return ts


def to_timedelta(value) -> pd.Timedelta:
    """Return *value* as a :class:`pandas.Timedelta`.

    Accepts a ``timedelta``, a ``numpy.timedelta64`` or a string such as
    ``"1h"``, ``"10min"`` or ``"1D"``.
    """
    td = pd.Timedelta(value)
    if td is pd.NaT:
        raise ValueError(f"not a valid time interval: {value!r}")
    return td


@dataclass(frozen=True, init=False)
class TimeWindow:
    """The span of time a network is generated over, ``[start, end]``.

    Both ends are included.  Assimilation windows are a separate matter,
    handled when the network is handed to dartobsgen.

    Parameters
    ----------
    start, end : datetime-like
        Any value :func:`to_timestamp` accepts.  ``end`` must be after
        ``start``.
    """

    start: pd.Timestamp
    end: pd.Timestamp

    def __init__(self, start, end):
        start_ts = to_timestamp(start)
        end_ts = to_timestamp(end)
        if end_ts <= start_ts:
            raise ValueError(
                f"TimeWindow end ({end_ts}) must be after start ({start_ts})."
            )
        object.__setattr__(self, "start", start_ts)
        object.__setattr__(self, "end", end_ts)

    @property
    def duration(self) -> pd.Timedelta:
        return self.end - self.start

    def contains(self, times) -> np.ndarray:
        """Boolean mask: which of *times* fall in ``[start, end]``."""
        t = pd.DatetimeIndex(np.atleast_1d(times))
        return np.asarray((t >= self.start) & (t <= self.end))

    def __repr__(self) -> str:
        return f"TimeWindow({self.start.isoformat()!r}, {self.end.isoformat()!r})"
