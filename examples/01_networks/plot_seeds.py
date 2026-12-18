"""
Seeds and reproducibility
=========================

Each platform has its own random generator, made from the network's
``seed`` and the platform's id. So:

- the same seed gives the same network;
- a different seed gives drifting platforms new paths;
- adding a platform leaves every other platform's observations unchanged.
"""

# %%
import matplotlib.pyplot as plt

import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
box = ol.BoundingBox(-82, -79, 7, 10)
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
region = box & ocean

floats = ol.deploy.random_in_region(ol.ArgoFloat, box, 6, seed=1, accept=ocean.contains,
                                    cycle="5D", diffusivity=300)
drifter = ol.SurfaceDrifter(-80.0, 9.75, every="6h", diffusivity=500)
platforms = [*floats, drifter]


def obs_of(net, platform_id):
    t = net.generate()
    return t[t.platform_id == platform_id].reset_index(drop=True)


network = ol.Network(window, platforms, region=region, seed=42)
same = ol.Network(window, platforms, region=region, seed=42)
other = ol.Network(window, platforms, region=region, seed=7)
bigger = ol.Network(window, [*platforms, ol.Mooring(-80.5, 8.0, every="1D")],
                    region=region, seed=42)

print("same seed, same table:", network.generate().equals(same.generate()))
print("seed 7 moves argo_float-0:",
      not obs_of(network, "argo_float-0").equals(obs_of(other, "argo_float-0")))
print("an extra mooring leaves argo_float-0 alone:",
      obs_of(network, "argo_float-0").equals(obs_of(bigger, "argo_float-0")))

# %%
# The floats start in the same places, because ``deploy`` has its own seed,
# but they drift differently:
fig, axs = plt.subplots(1, 2, figsize=(12, 5.5))
viz.plot_map(network, ax=axs[0], title="seed 42")
viz.plot_map(other, ax=axs[1], title="seed 7")
fig.tight_layout()
