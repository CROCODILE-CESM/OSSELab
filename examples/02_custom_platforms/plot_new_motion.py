"""
A new kind of motion
====================

Subclass :class:`~osselab.Motion`. Its ``realize(window, rng)`` method
draws any random parts **once** and returns a :class:`~osselab.Trajectory`,
which gives positions for any array of times.

This motion spirals outward from a release point, like a float caught in an
eddy. Its starting angle is random.
"""

# %%
# The motion and its trajectory
# -----------------------------
import numpy as np

import osselab as ol
from osselab import viz
from osselab.core.geo import displace
from osselab.data import get_example_data
from osselab.motion.base import as_ns

NS_PER_DAY = 86400e9


class Spiral(ol.Motion):
    def __init__(self, lon, lat, period_days=4.0, growth_km_per_day=0.4):
        self.lon, self.lat = lon, lat
        self.period = period_days * NS_PER_DAY             # ns per turn
        self.growth = growth_km_per_day * 1e3 / NS_PER_DAY  # metres per ns

    def realize(self, window, rng):
        # All randomness is drawn here, from this platform's own generator.
        return SpiralTrajectory(self, window.start.value, rng.uniform(0, 2 * np.pi))


class SpiralTrajectory(ol.Trajectory):
    def __init__(self, motion, t0, angle0):
        self.m, self.t0, self.angle0 = motion, t0, angle0

    def positions(self, times):
        dt = as_ns(times) - self.t0
        r = self.m.growth * dt
        angle = self.angle0 + 2 * np.pi * dt / self.m.period
        return displace(self.m.lon, self.m.lat, r * np.cos(angle), r * np.sin(angle))


# %%
# A platform that uses it
# -----------------------
eddy_float = ol.Platform(
    motion=Spiral(-81.5, 9.4),
    schedule=ol.Every("5h"),
    instruments=[ol.Instrument("DRIFTER_TEMPERATURE", "height (m)", [1], error_std=0.1)],
    platform_id="eddy-1",
)

window = ol.TimeWindow("2020-01-02", "2020-03-31")
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
network = ol.Network(window, [eddy_float], region=ol.BoundingBox(-82, -79, 7, 10) & ocean,
                     seed=3)
viz.plot_map(network, title="An eddy-following float")

# %%
# A different ``seed`` changes the starting angle. To give the platform a
# depth, add a ``vertical(times)`` method to the trajectory and use
# ``levels=None`` in the instrument so it records at that depth.
