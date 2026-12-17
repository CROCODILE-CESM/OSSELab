"""Plots and animations of networks and observation files.

Needs matplotlib (and plotly for :func:`animate_html`):
``pip install "osselab[viz]"``.

Every function takes a *source*: a :class:`~osselab.Network`, a
:class:`~osselab.TableNetwork`, an observation table, or the path of a
saved table or DART obs_seq file.  Networks give exact platform tracks;
other sources join each platform's observations in time order.
"""

from ._data import positions_at, snap_to_windows, tracks_from_obs
from .animate import animate, save_animation
from .interactive import animate_html
from .static import plot_counts, plot_coverage, plot_map, plot_section
from .style import DEFAULT_STYLES

__all__ = [
    "DEFAULT_STYLES",
    "animate",
    "animate_html",
    "plot_counts",
    "plot_coverage",
    "plot_map",
    "plot_section",
    "positions_at",
    "save_animation",
    "snap_to_windows",
    "tracks_from_obs",
]
