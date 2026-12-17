# Plots and animations

`osselab.viz` draws networks and observation files. It needs matplotlib,
and plotly for the interactive animation. pyDARTdiags already installs
both; otherwise use `pip install "osselab[viz]"`.

```python
from osselab import viz
```

Every function takes a *source*:

- a {class}`~osselab.Network`, which gives exact platform tracks;
- a {class}`~osselab.TableNetwork` or an observation table;
- the path of a saved table or of any DART `obs_seq` file, including real
  observations.

Sources without trajectories draw each platform's track by joining its
observations in time order. An `obs_seq` file does not record platforms,
so its observations show only as points.

The examples below use a three-month network in a small MOM6 domain off
Panama, with a land mask in its region.

## Tracks

{meth}`Network.tracks <osselab.Network.tracks>` gives every platform's
position over the window:

```python
tracks = network.tracks("1h")
```

It returns one row per platform per time. Its columns are `time`,
`longitude`, `latitude`, `vertical`, `active`, `phase`, `platform_id` and
`platform_type`. The tracks come from the same realized paths as the
observations, so a track always passes through its platform's
observations. Random drift is drawn once and is never redrawn. `active` is
false before a platform is deployed or after a ship arrives. `phase` labels
what a platform is doing, where its motion says: a glider is `descending`
or `ascending`, a balloon is `aloft` or on the `ground`.

## Maps and other static plots

```python
viz.plot_map(network)                          # tracks, observation positions, land
viz.plot_section(network, "glider-0")          # time against depth for one platform
viz.plot_counts(network, by="platform_type", freq="1D")
viz.plot_coverage(network, dlon=0.25, dlat=0.25)
```

```{image} ../_static/gallery/map.png
:alt: Map of a network with floats, a glider, a ship, a mooring and a drifter
:width: 520px
```

```{image} ../_static/gallery/section.png
:alt: A glider's dives with its observations
:width: 600px
```

Each function returns its matplotlib `Axes`, and accepts `ax=` to draw into
your own figure. The network's region sets the extent of maps. A
{class}`~osselab.GridMask` in the region is drawn as land.

## Animations

```python
anim = viz.animate(network, dt="12h", trail="5D")
viz.save_animation(anim, "network.gif")        # or .mp4 (needs ffmpeg), .html
```

```{image} ../_static/gallery/network.gif
:alt: Animation of the network
:width: 460px
```

Each frame shows:

- every active platform;
- a trail of where it has been, fading with age;
- a ring for each observation taken since the previous frame.

In a notebook, show the animation with
`IPython.display.HTML(anim.to_jshtml())`. Use `start` and `end` to animate
part of the window.

### Seeing what DART sees: `snap_to_windows`

When dartobsgen runs `perfect_model_obs` with a model state, every
observation in an assimilation window takes the state's time (see
{doc}`concepts`). `snap_to_windows=True` shows the observations that way:
a whole window's observations light up together at its analysis time.

```python
viz.animate(network, dt="12h", assimilation_frequency="30D",
            first_analysis="2020-01-16T12", snap_to_windows=True)
```

```{image} ../_static/gallery/snapped.png
:alt: Every observation of a 30-day window shown at its analysis time
:width: 460px
```

`assimilation_frequency` on its own adds the current window to the clock.
{func}`viz.snap_to_windows <osselab.viz.snap_to_windows>` gives the moved
table, with the original times kept in a `true_time` column.

### A nature-run background

```python
import xarray as xr

sst = xr.open_mfdataset("run.hist/*.nc")["tos"]   # (time, yh, xh), with geolon/geolat
viz.animate(network, background=sst.load(), background_kw={"cmap": "RdYlBu_r"})
```

The field is interpolated linearly in time to each frame. Its longitude
and latitude are taken from coordinates named `geolon`/`geolat`,
`lon`/`lat`, `longitude`/`latitude` or `xh`/`yh`.

## Interactive HTML

```python
viz.animate_html(network, "network.html", dt="6h")
```

This writes a single HTML file with play, pause and a time slider. Hover
over a marker to see its platform id. The file embeds plotly, so it works
offline (about 5 MB); pass `include_plotlyjs="cdn"` for a small file that
needs an internet connection to view.

## Styles

Each platform type has a colour and a marker
({data}`viz.DEFAULT_STYLES <osselab.viz.DEFAULT_STYLES>`). Types not in
that table, such as your own platforms, get spare colours. Override any of
them with `styles=`:

```python
viz.plot_map(network, styles={"glider": {"color": "black", "marker": "v"}})
```

## Command line

```bash
osselab plot network.yaml -o map.png
osselab animate network.yaml -o network.gif --dt 12h --trail 5D
osselab animate network.yaml -o network.mp4 --snap   # needs a dart: section
osselab animate network.yaml -o network.html         # interactive
```
