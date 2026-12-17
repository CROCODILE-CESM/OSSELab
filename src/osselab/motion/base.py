"""Motion: where a platform is over time.

A :class:`Motion` describes how a platform moves (a ship's waypoints and
speed, a float's drift statistics).  Calling :meth:`Motion.realize` with a
window and a random generator gives a :class:`Trajectory`: one concrete,
fixed path that can be asked for positions at any times.

Splitting the two lets the same path serve both the observations and the
tracks that plots and animations draw.  A random walk is drawn once, in
``realize``, so every later question about where the platform was gets the
same answer.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np

from ..core.window import TimeWindow


class Trajectory(ABC):
    """One realized path of a platform."""

    @abstractmethod
    def positions(self, times: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Return ``(lon, lat)`` arrays, in degrees, at *times*.

        Parameters
        ----------
        times : numpy.ndarray of datetime64[ns]
            Times within the window the trajectory was realized for.
        """

    def vertical(self, times: np.ndarray) -> np.ndarray | None:
        """The platform's own vertical position at *times*, or ``None``.

        Only platforms that move vertically (a glider, a balloon) have one.
        Instruments created with ``levels=None`` record at this position.
        """
        return None

    def active(self, times: np.ndarray) -> np.ndarray:
        """Boolean mask: is the platform deployed and working at *times*?

        Samples at inactive times are dropped.  The default is always
        active; a ship is active only between departure and arrival, a float
        only after deployment.
        """
        return np.ones(len(times), dtype=bool)

    def phase(self, times: np.ndarray) -> np.ndarray | None:
        """A label for what the platform is doing at *times*, or ``None``.

        Only for display: plots and animations can colour a track by it
        (a glider ``"descending"`` or ``"ascending"``, a balloon ``"aloft"``
        or ``"ground"``).  It never changes the observations.
        """
        return None


class Motion(ABC):
    """How a platform moves.  Subclass and implement :meth:`realize`."""

    @abstractmethod
    def realize(self, window: TimeWindow, rng: np.random.Generator) -> Trajectory:
        """Draw one concrete path over *window*.

        Deterministic motions ignore *rng*.  Random ones must take all their
        randomness from it, so a network's seed reproduces the path.
        """


def as_ns(times) -> np.ndarray:
    """*times* as int64 nanoseconds, for interpolation."""
    return np.asarray(times, dtype="datetime64[ns]").astype(np.int64)
