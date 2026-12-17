"""OSSELab: tools for Observing System Simulation Experiments."""

__version__ = "0.0.1"

from .core.region import BoundingBox, Region
from .core.window import TimeWindow
from .instruments import Instrument, profile
from .io.obs_seq import read_obs_seq, write_obs_seq
from .motion import Motion, Stationary, Trajectory
from .network import Network
from .platforms import Mooring, Platform, get_platform, register_platform
from .schedule import AtTimes, Every, Schedule

__all__ = [
    "AtTimes",
    "BoundingBox",
    "Every",
    "Instrument",
    "Mooring",
    "Motion",
    "Network",
    "Platform",
    "Region",
    "Schedule",
    "Stationary",
    "TimeWindow",
    "Trajectory",
    "__version__",
    "get_platform",
    "profile",
    "read_obs_seq",
    "register_platform",
    "write_obs_seq",
]
