"""Motion models: where a platform is over time."""

from .base import Motion, Trajectory
from .stationary import Stationary

__all__ = ["Motion", "Stationary", "Trajectory"]
