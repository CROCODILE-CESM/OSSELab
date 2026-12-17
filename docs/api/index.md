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

   write_obs_seq
   read_obs_seq
```

## Package

```{eval-rst}
.. currentmodule:: osselab

.. autosummary::
   :toctree: generated

   __version__
```
