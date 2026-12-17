"""Example platforms for the guide "Writing your own platform".

Use them from Python with ``import my_platforms``, or from YAML with
``imports: [my_platforms.py]``.  This file is also run by the test suite.
"""

import numpy as np

import osselab as ol
from osselab.core.geo import displace
from osselab.core.window import to_timedelta
from osselab.motion.base import as_ns
from osselab.platforms.ocean import NEAR_SURFACE_DEPTH

# ----------------------------------------------------------------------
# 1. A motion: circling a station
# ----------------------------------------------------------------------


class Circuit(ol.Motion):
    """Circle a fixed point, e.g. a wave glider holding station.

    The starting angle is random, drawn from the platform's own generator.
    """

    def __init__(self, lon, lat, radius=500.0, period="6h"):
        self.lon, self.lat = float(lon), float(lat)
        self.radius = float(radius)  # metres
        self.period = to_timedelta(period)

    def realize(self, window, rng):
        # All randomness is drawn here, once, so the path never changes.
        return _CircuitTrajectory(self, window.start, rng.uniform(0.0, 2.0 * np.pi))


class _CircuitTrajectory(ol.Trajectory):
    def __init__(self, circuit, start, phase0):
        self.c = circuit
        self.start_ns = start.value
        self.phase0 = phase0

    def positions(self, times):
        c = self.c
        angle = self.phase0 + 2.0 * np.pi * (as_ns(times) - self.start_ns) / c.period.value
        return displace(c.lon, c.lat, c.radius * np.cos(angle), c.radius * np.sin(angle))


# ----------------------------------------------------------------------
# 2. A schedule: sampling in bursts to save battery
# ----------------------------------------------------------------------


class Bursts(ol.Schedule):
    """Sample every ``interval`` for ``on`` at the start of each ``period``."""

    def __init__(self, period="1D", on="2h", interval="10min"):
        self.period = ol.Every(period)
        self.on = to_timedelta(on)
        self.interval = to_timedelta(interval)

    def times(self, window):
        starts = self.period.times(window)
        n = int(self.on / self.interval)
        offsets = np.arange(n) * self.interval.to_timedelta64().astype("timedelta64[ns]")
        t = (starts[:, None] + offsets[None, :]).ravel()
        return t[window.contains(t)]


# ----------------------------------------------------------------------
# 3. A preset: a registered platform with defaults
# ----------------------------------------------------------------------


@ol.register_platform("wave_glider")
class WaveGlider(ol.Platform):
    """A wave glider circling a station, measuring near-surface temperature in bursts."""

    def __init__(self, lon, lat, radius=500.0, period="6h", burst_every="1D",
                 sensors=(("DRIFTER_TEMPERATURE", 0.1),), platform_id=None):
        super().__init__(
            motion=Circuit(lon, lat, radius, period),
            schedule=Bursts(period=burst_every),
            instruments=ol.profile(sensors, [NEAR_SURFACE_DEPTH]),
            platform_id=platform_id,
        )


# ----------------------------------------------------------------------
# 4. A preset that samples in two patterns: override observe()
# ----------------------------------------------------------------------


@ol.register_platform("profiling_mooring")
class ProfilingMooring(ol.Platform):
    """A mooring with a fixed sensor near the top and a daily winched profile."""

    def __init__(self, lon, lat, fixed_depth=10.0, every="1h",
                 profile_depths=(10, 25, 50, 75, 100, 150, 200), profile_at="06:00",
                 platform_id=None):
        self.fixed = (ol.Every(every),
                      ol.profile([("MOORING_TEMPERATURE", 0.05)], [fixed_depth]))
        self.profiles = (ol.AtTimes([profile_at]),
                         ol.profile([("MOORING_TEMPERATURE", 0.05),
                                     ("MOORING_SALINITY", 1.0e-5)], profile_depths))
        super().__init__(
            motion=ol.Stationary(lon, lat),
            schedule=self.fixed[0],
            instruments=[*self.fixed[1], *self.profiles[1]],
            platform_id=platform_id,
        )

    def observe(self, window, trajectory):
        return self._finish(
            self.observe_with(window, trajectory, schedule, instruments)
            for schedule, instruments in (self.fixed, self.profiles)
        )
