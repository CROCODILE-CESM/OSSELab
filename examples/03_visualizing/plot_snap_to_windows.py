"""
What DART sees: snapping to windows
===================================

:func:`osselab.run_osse` gives ``perfect_model_obs`` one model state for
each assimilation window. DART cannot advance the model between
observations, so **every observation in a window takes the state's time**.
Window *k* is centred on its analysis time, ``first_analysis + k * frequency``.

:func:`osselab.viz.snap_to_windows` shows this time shift, and keeps the
original times in ``true_time``. Your network and its ``obs_seq.in`` keep
the true times; only the DART run moves them.
"""

# %%
import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
box = ol.BoundingBox(-82, -79, 7, 10)
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))

floats = ol.deploy.random_in_region(ol.ArgoFloat, box, 6, seed=1, accept=ocean.contains,
                                    cycle="5D", diffusivity=200)
network = ol.Network(window, [*floats, ol.SurfaceDrifter(-80.0, 9.75, every="6h")],
                     region=box & ocean, seed=42)

snapped = viz.snap_to_windows(network.generate(), "30D", first_analysis="2020-01-16T12")
shift = (snapped.time - snapped.true_time).abs()
print("largest time shift:", shift.max())
print("mean time shift:   ", shift.mean().round("1h"))
snapped[["true_time", "time", "platform_id", "type"]].sample(6, random_state=0)

# %%
# With 30-day windows an observation can move by up to 15 days. With
# daily model output and a one-day ``assimilation_frequency``, the most is
# 12 hours.
#
# In an animation, ``snap_to_windows=True`` makes a whole window's
# observations appear together at its analysis time:
anim = viz.animate(network, dt="2D", trail="6D", assimilation_frequency="30D",
                   first_analysis="2020-01-16T12", snap_to_windows=True)
