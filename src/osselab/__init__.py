"""OSSELab: tools for Observing System Simulation Experiments."""

__version__ = "0.0.1"

from . import deploy
from .core.region import BoundingBox, GridMask, Region
from .core.window import TimeWindow
from .instruments import Instrument, profile
from .io.obs_seq import read_obs_seq, write_obs_seq
from .motion import (
    BalloonAscent,
    Motion,
    RandomDrift,
    Sawtooth,
    Stationary,
    TrackFile,
    Trajectory,
    WaypointTrack,
)
from .network import Network
from .platforms import (
    ArgoFloat,
    Glider,
    Mooring,
    Platform,
    RadiosondeStation,
    Ship,
    SurfaceDrifter,
    SurfaceStation,
    get_platform,
    register_platform,
    registered_platforms,
)
from .schedule import AtTimes, Every, Schedule

__all__ = [
    "ArgoFloat",
    "AtTimes",
    "BalloonAscent",
    "BoundingBox",
    "Every",
    "Glider",
    "GridMask",
    "Instrument",
    "Mooring",
    "Motion",
    "Network",
    "Platform",
    "RadiosondeStation",
    "RandomDrift",
    "Region",
    "Sawtooth",
    "Schedule",
    "Ship",
    "Stationary",
    "SurfaceDrifter",
    "SurfaceStation",
    "TimeWindow",
    "TrackFile",
    "Trajectory",
    "WaypointTrack",
    "__version__",
    "deploy",
    "get_platform",
    "profile",
    "read_obs_seq",
    "register_platform",
    "registered_platforms",
    "write_obs_seq",
]
