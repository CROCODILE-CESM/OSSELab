"""Observing platforms."""

from .atmosphere import RadiosondeStation, SurfaceStation
from .base import Platform, get_platform, register_platform, registered_platforms
from .ocean import ArgoFloat, Glider, Mooring, Ship, SurfaceDrifter

__all__ = [
    "ArgoFloat",
    "Glider",
    "Mooring",
    "Platform",
    "RadiosondeStation",
    "Ship",
    "SurfaceDrifter",
    "SurfaceStation",
    "get_platform",
    "register_platform",
    "registered_platforms",
]
