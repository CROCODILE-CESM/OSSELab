"""
A network from YAML
===================

Every Python argument has a YAML key (see :doc:`/user_guide/yaml`). On disk
you would use :func:`osselab.load_config` or the ``osselab`` command::

    osselab validate network.yaml
    osselab plot network.yaml -o map.png

Here the YAML is a string, read with ``config_from_dict``.
"""

# %%
import yaml

from osselab import viz
from osselab.data import get_example_data
from osselab.io.config import config_from_dict

mask_file = get_example_data("panama_static.nc")

config_text = f"""
window: {{start: 2020-01-02, end: 2020-03-31}}
region:
  lon: [-82, -79]
  lat: [7, 10]
  mask: {{nc: {mask_file}}}
seed: 42
platforms:
  - type: argo_float
    deploy: {{random_in_region: 4, seed: 5}}
    cycle: 10D
  - type: mooring
    deploy: {{at: [[-79.975, 9.725], [-81.275, 9.625]]}}
    depths: [10, 100, 300]
    every: 1D
  - type: glider
    waypoints: [[-79.9, 7.6], [-79.3, 7.9]]
    max_depth: 300
    every: 1h
    loop: true
"""

config = config_from_dict(yaml.safe_load(config_text))
config.network.summary()

# %%
# ``config.network`` is an ordinary :class:`~osselab.Network`. With a
# ``dart:`` section, ``config.run()`` also runs it through
# ``perfect_model_obs`` (see :doc:`/user_guide/running`).
viz.plot_map(config.network)
