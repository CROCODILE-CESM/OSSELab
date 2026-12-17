"""Motion: where a platform is over time.

A :class:`Motion` describes how a platform moves (a ship's waypoints and
speed, a float's drift statistics).  Calling :meth:`Motion.realize` with a
window and a random generator gives a :class:`Trajectory`: one concrete,
fixed path that can be asked for positions at any times.

Splitting the two lets the same path serve both the observations and,
later, the animation track.  A random walk is drawn once, in ``realize``,
so every later question about where the platform was gets the same answer.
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


class Motion(ABC):
    """How a platform moves.  Subclass and implement :meth:`realize`."""

    @abstractmethod
    def realize(self, window: TimeWindow, rng: np.random.Generator) -> Trajectory:
        """Draw one concrete path over *window*.

        Deterministic motions ignore *rng*.  Random ones must take all their
        randomness from it, so a network's seed reproduces the path.
        """
