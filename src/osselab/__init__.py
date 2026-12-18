"""OSSELab: tools for Observing System Simulation Experiments."""

__version__ = "0.0.1"

from . import data, deploy
from .core.region import BoundingBox, GridMask, Region
from .core.window import TimeWindow
from .instruments import Instrument, profile
from .io.config import load_config
from .io.obs_seq import read_obs_seq, write_obs_seq
from .io.table import load_table, save_table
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
from .network import Network, TableNetwork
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
from .run import run_osse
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
    "TableNetwork",
    "TimeWindow",
    "TrackFile",
    "Trajectory",
    "WaypointTrack",
    "__version__",
    "data",
    "deploy",
    "get_platform",
    "load_config",
    "load_table",
    "profile",
    "read_obs_seq",
    "register_platform",
    "registered_platforms",
    "run_osse",
    "save_table",
    "write_obs_seq",
]
