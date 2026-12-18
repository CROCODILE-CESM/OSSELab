"""
Values from a nature run
========================

:func:`osselab.run_osse` splits a network into assimilation windows. For
each window it takes one MOM6 state from the nature run and runs DART's
``perfect_model_obs``, which writes an ``obs_seq.<time>.out`` file holding
the values.

You need:

- a ``perfect_model_obs`` run directory: the executable, an ``input.nml``
  whose ``obs_kind_nml`` lists every obs type in the network, and the
  files the model interface reads;
- the nature run's output files;
- the ``dartobsgen`` extra: ``pip install "osselab[dartobsgen]"``.

See :doc:`/user_guide/dart` for details and troubleshooting.
"""

# sphinx_gallery_thumbnail_path = '_static/gallery/map.png'

# %%
# Set these to your own run.
from pathlib import Path

PMO_RUN_DIR = Path("/path/to/panama_3months")
MODEL_OUTPUT = str(PMO_RUN_DIR / "panama_3months.hist" / "*.nc")
OUT = Path("osselab_output")

# %%
# The network
# -----------
import osselab as ol

window = ol.TimeWindow("2020-01-02", "2020-03-31")
box = ol.BoundingBox(-82, -79, 7, 10)
ocean = ol.GridMask.from_netcdf(PMO_RUN_DIR / "mom6.static.nc")

floats = ol.deploy.random_in_region(ol.ArgoFloat, box, 6, seed=1, accept=ocean.contains,
                                    cycle="5D", depths=[5, 10, 50, 100, 300, 500, 1000])
network = ol.Network(
    window,
    [*floats, ol.Glider([(-80.0, 9.7), (-80.4, 9.65)], max_depth=500, depart="2020-01-20")],
    region=box & ocean,
    seed=42,
)

# %%
# Running ``perfect_model_obs``
# -----------------------------
# One ``obs_seq`` per 30-day window, run two windows at a time. This
# checks first that every obs type is in ``input.nml``.
files = ol.run_osse(
    network,
    pmo_run_dir=PMO_RUN_DIR,
    assimilation_frequency="30D",
    model_output=MODEL_OUTPUT,
    output_dir=OUT / "obs_out",
    state_cache=OUT / "state_cache",
    max_workers=2,
)

# %%
# Looking at the values
# ---------------------
# Read the output with pyDARTdiags. A QC of 0 means ``perfect_model_obs``
# computed a value; observations below the sea floor or outside the model
# domain come back as missing (``-888888``).
import matplotlib.pyplot as plt
import pandas as pd
from pydartdiags.obs_sequence.obs_sequence import ObsSequence

df = pd.concat(ObsSequence(f).df for f in files)
good = df[df.DART_quality_control == 0]
print(f"{len(good)} of {len(df)} observations have values")

temps = good[good.type.str.endswith("TEMPERATURE")]
fig, ax = plt.subplots(figsize=(6, 5))
for obs_type, g in temps.groupby("type"):
    ax.scatter(g.truth, g.vertical, s=8, label=obs_type)
ax.invert_yaxis()
ax.set(xlabel="temperature (°C)", ylabel="depth (m)", title="Synthetic temperatures (truth)")
ax.legend()
