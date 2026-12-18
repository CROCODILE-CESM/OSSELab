# API reference

Everything below is importable directly from `osselab`.

## Network

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   Network
   TimeWindow
   Region
   BoundingBox
   GridMask
```

## Platforms

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   Platform
   Mooring
   ArgoFloat
   SurfaceDrifter
   Glider
   Ship
   RadiosondeStation
   SurfaceStation
   register_platform
   get_platform
   registered_platforms
```

## Building blocks

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   Motion
   Trajectory
   Stationary
   WaypointTrack
   RandomDrift
   Sawtooth
   TrackFile
   BalloonAscent
   Schedule
   Every
   AtTimes
   Instrument
   profile
```

## Deployment

```{eval-rst}
.. autosummary::
   :toctree: generated
   :nosignatures:

   deploy.random_in_region
   deploy.regular_grid
   deploy.at_positions
```

## Reading and writing

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   TableNetwork
   save_table
   load_table
   write_obs_seq
   read_obs_seq
   load_config
```

## Running through DART

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   run_osse
   run.coverage_report
   run.verify_obs_kinds
   run.obs_kinds_from_nml
   run.ObsKindError
   io.config.OSSEConfig
   io.config.DartSettings
   io.config.ConfigError
```

## Plots and animations

Import with `from osselab import viz`.

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   viz.plot_map
   viz.plot_section
   viz.plot_counts
   viz.plot_coverage
   viz.animate
   viz.save_animation
   viz.animate_html
   viz.snap_to_windows
   viz.tracks_from_obs
   viz.positions_at
```

## Example data

```{eval-rst}
.. automodule:: osselab.data
   :no-members:

.. currentmodule:: osselab

.. autosummary::
   :toctree: generated
   :nosignatures:

   data.get_example_data
   data.example_data_files
```

## Package

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated

   __version__
```
