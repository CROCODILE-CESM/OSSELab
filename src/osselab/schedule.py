"""Schedules: when a platform samples."""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from collections.abc import Iterable

import numpy as np
import pandas as pd

from .core.window import TimeWindow, to_timedelta, to_timestamp


class Schedule(ABC):
    """When a platform samples.  Subclass and implement :meth:`times`."""

    @abstractmethod
    def times(self, window: TimeWindow) -> np.ndarray:
        """Sample times within *window* (both ends included), ascending.

        Returns
        -------
        numpy.ndarray of datetime64[ns]
        """


class Every(Schedule):
    """Sample at a fixed interval.

    Samples fall at ``anchor + k * interval`` for whole ``k``, so samples
    stay on the same clock (say, on the hour) whatever window is asked for.

    Parameters
    ----------
    interval : timedelta-like
        Time between samples, e.g. ``"1h"``, ``"10min"``, ``"1D"``.
    anchor : datetime-like, optional
        A time the samples line up with.  Defaults to the window start.
    """

    def __init__(self, interval, anchor=None):
        self.interval = to_timedelta(interval)
        if self.interval <= pd.Timedelta(0):
            raise ValueError(f"interval must be positive; got {self.interval}.")
        self.anchor = None if anchor is None else to_timestamp(anchor)

    def times(self, window: TimeWindow) -> np.ndarray:
        anchor = window.start if self.anchor is None else self.anchor
        k0 = math.ceil((window.start - anchor) / self.interval)
        k1 = math.floor((window.end - anchor) / self.interval)
        if k1 < k0:
            return np.array([], dtype="datetime64[ns]")
        steps = np.arange(k0, k1 + 1, dtype=np.int64)
        start = np.datetime64(anchor.to_datetime64(), "ns")
        return start + steps * self.interval.to_timedelta64().astype("timedelta64[ns]")

    def __repr__(self) -> str:
        return f"Every({str(self.interval)!r})"


class AtTimes(Schedule):
    """Sample at the same times every day, e.g. radiosonde launches.

    Parameters
    ----------
    times_of_day : iterable of str or timedelta-like
        Times after midnight UTC, e.g. ``["00:00", "12:00"]``.
    """

    def __init__(self, times_of_day: Iterable):
        offsets = []
        for t in times_of_day:
            td = to_timedelta(f"{t}:00" if isinstance(t, str) and t.count(":") == 1 else t)
            if not pd.Timedelta(0) <= td < pd.Timedelta(days=1):
                raise ValueError(f"time of day must be in [00:00, 24:00); got {t!r}.")
            offsets.append(td)
        if not offsets:
            raise ValueError("AtTimes needs at least one time of day.")
        self.times_of_day = sorted(set(offsets))

    def times(self, window: TimeWindow) -> np.ndarray:
        days = pd.date_range(window.start.normalize(), window.end.normalize(), freq="D")
        cand = pd.DatetimeIndex(
            [d + off for d in days for off in self.times_of_day]
        )
        cand = cand[(cand >= window.start) & (cand <= window.end)]
        return cand.to_numpy(dtype="datetime64[ns]")

    def __repr__(self) -> str:
        shown = [
            f"{int(t.total_seconds()) // 3600:02d}:{int(t.total_seconds()) % 3600 // 60:02d}"
            for t in self.times_of_day
        ]
        return f"AtTimes({shown!r})"
