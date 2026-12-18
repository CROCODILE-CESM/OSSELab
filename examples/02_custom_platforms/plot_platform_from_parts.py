"""
A platform from existing parts
==============================

A platform is a **motion** (where it is), a **schedule** (when it samples)
and **instruments** (what each sample records). This lawnmower survey uses
only built-in parts: a :class:`~osselab.WaypointTrack` through back-and-forth
lines, sampled every hour.

See :doc:`/user_guide/custom_platforms` for the other ways to make a
platform.
"""

# %%
import numpy as np

import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
region = ol.BoundingBox(-82, -79, 7, 10) & ocean

# Survey lines 0.2 degrees apart, run alternately east and west.
waypoints = []
for i, lat in enumerate(np.arange(7.4, 8.21, 0.2)):
    ends = [(-79.9, lat), (-79.3, lat)]
    waypoints += ends if i % 2 == 0 else ends[::-1]

survey = ol.Platform(
    motion=ol.WaypointTrack(waypoints, speed=2.0, depart="2020-03-01"),  # m/s
    schedule=ol.Every("1h"),
    instruments=[ol.Instrument("CTD_TEMPERATURE", "height (m)", [5, 50], error_std=0.05)],
    platform_id="survey-1",
)
network = ol.Network(window, [survey], region=region)
network.summary()

# %%
viz.plot_map(network, title="A lawnmower survey")
