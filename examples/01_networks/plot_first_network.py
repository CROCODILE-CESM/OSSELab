"""
A first network
===============

A network is a time window, a region and some platforms. This one has a
single mooring. :meth:`~osselab.Network.generate` gives the observation
table, with one row per observation.
"""

# %%
# The window and the region
# -------------------------
# The region is a box combined with the model's land mask (``&``), so
# observations over land are dropped.
import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
region = ol.BoundingBox(-82, -79, 7, 10) & ocean
print(window)
print(region)

# %%
# One mooring
# -----------
# A mooring stays in one place and samples at fixed depths.
mooring = ol.Mooring(-79.975, 9.725, depths=[10, 100, 300], every="6h")
network = ol.Network(window, [mooring], region=region, seed=0)

table = network.generate()
table.head(8)

# %%
# The table holds locations, obs types and error variances but no values.
# DART's ``perfect_model_obs`` fills in the values from a nature run.
# :meth:`~osselab.Network.summary` counts the observations:
network.summary()

# %%
# Where it is
# -----------
viz.plot_map(network)
