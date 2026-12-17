"""Observing platforms."""

from .base import Platform, get_platform, register_platform, registered_platforms
from .ocean import Mooring

__all__ = ["Mooring", "Platform", "get_platform", "register_platform", "registered_platforms"]
