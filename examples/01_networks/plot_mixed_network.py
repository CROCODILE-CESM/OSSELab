"""
A mixed ocean network
=====================

Argo floats, moorings, a glider, a ship and a surface drifter. The presets
are:

================== ============================================
Preset             Moves by
================== ============================================
``ArgoFloat``      random drift, a profile every ``cycle``
``SurfaceDrifter`` random drift, near the surface
``Glider``         sawtooth dives along waypoints
``Ship``           great circles between waypoints
``Mooring``        stays put
================== ============================================
"""

# %%
# Building the network
# --------------------
# :func:`osselab.deploy.random_in_region` places a fleet of floats.
# ``accept=ocean.contains`` rejects positions on land.
import matplotlib.pyplot as plt

import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
box = ol.BoundingBox(-82, -79, 7, 10)
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))

floats = ol.deploy.random_in_region(
    ol.ArgoFloat, box, 6, seed=1, accept=ocean.contains,
    cycle="5D", diffusivity=200, depths=[5, 10, 50, 100, 300, 500, 1000],
)
platforms = [
    *floats,
    ol.Mooring(-79.975, 9.725, depths=[10, 100, 300], every="1D"),
    ol.Mooring(-81.275, 9.625, depths=[10, 100, 300], every="1D"),
    ol.Glider([(-80.0, 9.7), (-80.4, 9.65)], max_depth=500, every="30min",
              depart="2020-01-20"),
    ol.Ship([(-81.2, 9.65), (-79.3, 9.85)], speed_knots=10, depart="2020-02-10",
            profile_every="3h",
            underway_sensors=[("CTD_TEMPERATURE", 0.2), ("CTD_SALINITY", 1e-4)]),
    ol.SurfaceDrifter(-80.0, 9.75, every="6h", diffusivity=500),
]
network = ol.Network(window, platforms, region=box & ocean, seed=42)
print(network.platform_ids)
network.summary()

# %%
# A map
# -----
# Lines are the platforms' paths and markers are where they observed.
viz.plot_map(network)

# %%
# A glider's dives
# ----------------
# The glider's instruments record at its own depth, so its observations
# lie along the sawtooth.
viz.plot_section(network, "glider-0")

# %%
# Counts and coverage
# -------------------
fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.5))
viz.plot_counts(network, ax=a, by="platform_type", freq="1D")
viz.plot_coverage(network, ax=b, dlon=0.25, dlat=0.25)
fig.tight_layout()
