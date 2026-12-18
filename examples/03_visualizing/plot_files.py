"""
Saving networks and writing obs_seq files
=========================================

- :meth:`~osselab.Network.save` writes the observation table (``.csv``,
  ``.nc`` or ``.parquet``). :func:`osselab.load_table` reads it back, and
  :class:`osselab.TableNetwork` wraps it as a network.
- :meth:`~osselab.Network.write_obs_seq` writes one DART ``obs_seq``
  template for the whole window.

The viz functions accept these files, as well as any other ``obs_seq``,
including real observations.
"""

# %%
import tempfile
from pathlib import Path

import matplotlib.pyplot as plt

import osselab as ol
from osselab import viz
from osselab.data import get_example_data

window = ol.TimeWindow("2020-01-02", "2020-03-31")
box = ol.BoundingBox(-82, -79, 7, 10)
ocean = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
floats = ol.deploy.random_in_region(ol.ArgoFloat, box, 4, seed=1, accept=ocean.contains,
                                    cycle="5D", diffusivity=200)
network = ol.Network(window, [*floats, ol.Mooring(-79.975, 9.725, every="1D")],
                     region=box & ocean, seed=42)

out = Path(tempfile.mkdtemp())
network.save(out / "network.csv")
network.write_obs_seq(out / "obs_seq.in")

back = ol.read_obs_seq(out / "obs_seq.in")
print(len(back), "observations read back from obs_seq.in")
back.groupby("type").size()

# %%
# An ``obs_seq`` records no platforms, so it plots as points without
# tracks. A saved table keeps the platform ids, so its tracks are drawn by
# joining each platform's observations in time order.
fig, axs = plt.subplots(1, 2, figsize=(12, 5.5))
viz.plot_map(out / "network.csv", ax=axs[0], region=box, mask=ocean,
             title="from network.csv")
viz.plot_map(out / "obs_seq.in", ax=axs[1], region=box, mask=ocean,
             title="from obs_seq.in")
fig.tight_layout()
