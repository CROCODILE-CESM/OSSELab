"""
Animating a network
===================

:func:`osselab.viz.animate` shows every active platform with a fading
trail. Each observation taken since the previous frame appears as a ring.
This animation covers three weeks.

Save an animation with :func:`osselab.viz.save_animation` (``.gif``,
``.mp4`` or ``.html``). In a notebook, show it with
``IPython.display.HTML(anim.to_jshtml())``.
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
network = ol.Network(
    window,
    [
        *floats,
        ol.Mooring(-79.975, 9.725, depths=[10, 100], every="1D"),
        ol.Glider([(-80.0, 9.7), (-80.4, 9.65)], max_depth=500, every="30min",
                  depart="2020-02-04", loop=True),
        ol.Ship([(-81.2, 9.65), (-79.3, 9.85)], speed_knots=5, depart="2020-02-10"),
        ol.SurfaceDrifter(-80.0, 9.75, every="6h", diffusivity=500),
    ],
    region=box & ocean,
    seed=42,
)

anim = viz.animate(network, dt="12h", trail="5D", start="2020-02-05", end="2020-02-25")

# %%
# Tracks
# ------
# The positions behind the animation come from
# :meth:`~osselab.Network.tracks`. Its ``phase`` column labels what a
# platform is doing, where its motion says.
tracks = network.tracks("6h")
tracks[(tracks.platform_id == "glider-0") & tracks.active].head()
