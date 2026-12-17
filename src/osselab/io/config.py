"""YAML configuration: a network, and optionally how to run it through DART.

The YAML maps one to one onto the Python API.  Each platform entry names a
registered platform ``type``, and its other keys are that class's
arguments::

    window: {start: 2020-01-02, end: 2020-01-31}
    region:
      lon: [-82, -79]
      lat: [7, 10]
      mask: {nc: mom6.static.nc}          # wet, geolon, geolat by default
    seed: 42
    platforms:
      - type: argo_float
        deploy: {random_in_region: 20, seed: 1}
        cycle: 5D
        depths: [5, 10, 50, 100, 500, 1000]
      - type: ship
        waypoints: [[-81.2, 9.65], [-79.3, 9.85]]
        speed_knots: 10
        profile_every: 3h
      - type: custom
        platform_id: auv-1
        motion: {type: track_file, path: auv.csv, vertical: depth}
        schedule: {every: 10min}
        instruments:
          - {obs_type: GLIDER_TEMPERATURE, vert_unit: height (m), levels: null, error_std: 0.05}
    dart:
      pmo_run_dir: /path/to/pmo_run
      model_output: /path/to/run.hist/*.nc
      assimilation_frequency: 1D
      output_dir: obs_out

Relative paths are taken relative to the YAML file's folder.  ``sensors``
(and ``underway_sensors``, ``profile_sensors``) may be a mapping
``{OBS_TYPE: error_std}`` or a list of ``[OBS_TYPE, error_std]`` pairs.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .. import deploy as deploy_mod
from ..core.region import BoundingBox, GridMask, Region
from ..core.window import TimeWindow, to_timedelta, to_timestamp
from ..instruments import Instrument
from ..motion import (
    BalloonAscent,
    Motion,
    RandomDrift,
    Sawtooth,
    Stationary,
    TrackFile,
    WaypointTrack,
)
from ..network import Network
from ..platforms.base import Platform, get_platform
from ..schedule import AtTimes, Every, Schedule


class ConfigError(ValueError):
    """The configuration is not valid; the message says where."""


_TOP_KEYS = {"imports", "window", "region", "seed", "platforms", "dart"}
_DART_KEYS = {
    "pmo_run_dir", "assimilation_frequency", "output_dir", "model_output", "state_cache",
    "first_analysis", "end", "output_prefix", "max_workers", "check_obs_kinds",
}


@dataclass
class DartSettings:
    """The ``dart:`` section: how to run the network through ``perfect_model_obs``.

    The fields are the arguments of :func:`osselab.run.run_osse`.
    """

    pmo_run_dir: Path
    assimilation_frequency: pd.Timedelta
    output_dir: Path
    model_output: str | None = None
    state_cache: Path | None = None
    first_analysis: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    output_prefix: str = "obs_seq"
    max_workers: int | None = 1
    check_obs_kinds: bool = True


@dataclass
class OSSEConfig:
    """A loaded configuration."""

    network: Network
    dart: DartSettings | None
    path: Path | None = None

    def run(self, **overrides) -> list[str]:
        """Run the network through DART as the ``dart:`` section says."""
        from ..run import run_osse

        if self.dart is None:
            raise ConfigError("the configuration has no dart: section.")
        d = self.dart
        kwargs = {
            "output_dir": d.output_dir,
            "model_output": d.model_output,
            "state_cache": d.state_cache or d.output_dir / "state_cache",
            "first_analysis": d.first_analysis,
            "end": d.end,
            "output_prefix": d.output_prefix,
            "max_workers": d.max_workers,
            "check_obs_kinds": d.check_obs_kinds,
        }
        kwargs.update(overrides)
        return run_osse(self.network, d.pmo_run_dir, d.assimilation_frequency, **kwargs)


def load_config(path) -> OSSEConfig:
    """Read a YAML configuration file."""
    import yaml

    path = Path(path)
    with open(path) as fh:
        data = yaml.safe_load(fh)
    cfg = config_from_dict(data, base_dir=path.parent)
    cfg.path = path
    return cfg


def config_from_dict(data: dict[str, Any], base_dir=".") -> OSSEConfig:
    """Build a configuration from a dict shaped like the YAML."""
    if not isinstance(data, dict):
        raise ConfigError("the configuration must be a mapping (key: value pairs).")
    unknown = set(data) - _TOP_KEYS
    if unknown:
        raise ConfigError(f"unknown top-level key(s) {sorted(unknown)}; "
                          f"allowed: {sorted(_TOP_KEYS)}.")
    base = Path(base_dir)

    _imports(data.get("imports"), base)
    window = _window(_require(data, "window", "top level"))
    region, bbox, mask = _region(data.get("region"), base)
    platforms_spec = _require(data, "platforms", "top level")
    if not isinstance(platforms_spec, list) or not platforms_spec:
        raise ConfigError("platforms must be a non-empty list.")
    platforms: list[Platform] = []
    for i, spec in enumerate(platforms_spec):
        where = f"platforms[{i}]"
        if isinstance(spec, dict) and "type" in spec:
            where += f" ({spec['type']})"
        try:
            platforms.extend(_platforms(spec, base, bbox, mask))
        except ConfigError as exc:
            raise ConfigError(f"{where}: {exc}") from None
        except (TypeError, ValueError, KeyError, RuntimeError) as exc:
            raise ConfigError(f"{where}: {exc}") from exc
    try:
        network = Network(window, platforms, region=region, seed=int(data.get("seed", 0)))
    except (TypeError, ValueError) as exc:
        raise ConfigError(str(exc)) from exc
    dart = _dart(data["dart"], base) if data.get("dart") is not None else None
    return OSSEConfig(network=network, dart=dart)


# ----------------------------------------------------------------------
# Pieces
# ----------------------------------------------------------------------


def _imports(spec, base: Path) -> None:
    """Import modules that register platforms, so their types can be used.

    Each item is a ``.py`` file (relative to the YAML file's folder) or the
    name of an importable module.  A file is imported as a module named
    after it, with its folder added to ``sys.path``, so parallel workers
    can import it again when they unpickle the network.
    """
    if spec is None:
        return
    if isinstance(spec, str):
        spec = [spec]
    if not isinstance(spec, list):
        raise ConfigError("imports must be a list of .py files or module names.")
    import importlib
    import sys

    for item in spec:
        item = str(item)
        try:
            if item.endswith(".py"):
                path = _path(item, base).resolve()
                if not path.exists():
                    raise ConfigError(f"imports: {path} not found.")
                folder = str(path.parent)
                if folder not in sys.path:
                    sys.path.insert(0, folder)
                module = importlib.import_module(path.stem)
                if Path(getattr(module, "__file__", "") or "").resolve() != path:
                    raise ConfigError(
                        f"imports: {item!r} is shadowed by the module {path.stem!r} at "
                        f"{module.__file__}; rename the file."
                    )
            else:
                importlib.import_module(item)
        except ConfigError:
            raise
        except Exception as exc:
            raise ConfigError(f"imports: could not import {item!r}: {exc}") from exc


def _require(d: dict, key: str, where: str):
    if key not in d:
        raise ConfigError(f"{where}: missing required key {key!r}.")
    return d[key]


def _path(value, base: Path) -> Path:
    p = Path(str(value)).expanduser()
    return p if p.is_absolute() else base / p


def _window(spec) -> TimeWindow:
    if not isinstance(spec, dict):
        raise ConfigError("window must be a mapping with start and end.")
    try:
        return TimeWindow(_require(spec, "start", "window"), _require(spec, "end", "window"))
    except ValueError as exc:
        raise ConfigError(f"window: {exc}") from exc


def _bbox(spec, where) -> BoundingBox:
    try:
        lon, lat = spec["lon"], spec["lat"]
        return BoundingBox(lon[0], lon[1], lat[0], lat[1])
    except (KeyError, IndexError, TypeError) as exc:
        raise ConfigError(f"{where}: needs lon: [west, east] and lat: [south, north].") from exc
    except ValueError as exc:
        raise ConfigError(f"{where}: {exc}") from exc


def _region(spec, base) -> tuple[Region | None, BoundingBox | None, GridMask | None]:
    if spec is None:
        return None, None, None
    if not isinstance(spec, dict):
        raise ConfigError("region must be a mapping.")
    unknown = set(spec) - {"lon", "lat", "mask"}
    if unknown:
        raise ConfigError(f"region: unknown key(s) {sorted(unknown)}.")
    bbox = _bbox(spec, "region") if ("lon" in spec or "lat" in spec) else None
    mask = None
    if spec.get("mask") is not None:
        m = spec["mask"]
        if not isinstance(m, dict) or "nc" not in m:
            raise ConfigError("region.mask needs nc: <netCDF file>.")
        mask = GridMask.from_netcdf(_path(m["nc"], base), mask_var=m.get("var", "wet"),
                                    lon_var=m.get("lon", "geolon"),
                                    lat_var=m.get("lat", "geolat"))
    parts = [r for r in (bbox, mask) if r is not None]
    if not parts:
        return None, None, None
    region = parts[0] if len(parts) == 1 else parts[0] & parts[1]
    return region, bbox, mask


def _sensors(value):
    if isinstance(value, dict):
        return [(str(k), float(v)) for k, v in value.items()]
    return [(str(p[0]), float(p[1])) for p in value]


def _instrument(spec) -> Instrument:
    if isinstance(spec, Instrument):
        return spec
    if not isinstance(spec, dict):
        raise ConfigError("each instrument must be a mapping.")
    unknown = set(spec) - {"obs_type", "vert_unit", "levels", "error_std"}
    if unknown:
        raise ConfigError(f"instrument: unknown key(s) {sorted(unknown)}.")
    return Instrument(
        _require(spec, "obs_type", "instrument"),
        _require(spec, "vert_unit", "instrument"),
        _require(spec, "levels", "instrument"),  # null: at the platform's vertical
        _require(spec, "error_std", "instrument"),
    )


def _kwargs(spec: dict) -> dict:
    out = {}
    for key, value in spec.items():
        if key.endswith("sensors"):
            value = _sensors(value)
        elif key == "instruments":
            value = [_instrument(i) for i in value]
        out[key] = value
    return out


def _schedule(spec) -> Schedule:
    if isinstance(spec, Schedule):
        return spec
    if not isinstance(spec, dict):
        raise ConfigError("schedule must be a mapping, e.g. {every: 1h}.")
    if "every" in spec:
        return Every(spec["every"], anchor=spec.get("anchor"))
    if "at_times" in spec:
        return AtTimes(spec["at_times"])
    raise ConfigError("schedule needs every: <interval> or at_times: [HH:MM, ...].")


_MOTIONS = {
    "stationary": Stationary,
    "waypoint_track": WaypointTrack,
    "random_drift": RandomDrift,
    "sawtooth": Sawtooth,
    "track_file": TrackFile,
    "balloon_ascent": BalloonAscent,
}


def _motion(spec, base: Path) -> Motion:
    if isinstance(spec, Motion):
        return spec
    if not isinstance(spec, dict) or "type" not in spec:
        raise ConfigError(f"motion needs a type: one of {sorted(_MOTIONS)}.")
    spec = dict(spec)
    kind = spec.pop("type")
    if kind not in _MOTIONS:
        raise ConfigError(f"unknown motion type {kind!r}; use one of {sorted(_MOTIONS)}.")
    if kind == "track_file":
        spec["source"] = _path(spec.pop("path", spec.pop("source", "")), base)
    if kind == "sawtooth":
        spec["horizontal"] = _motion(_require(spec, "horizontal", "sawtooth"), base)
    if kind == "balloon_ascent":
        spec["launches"] = _schedule(_require(spec, "launches", "balloon_ascent"))
    if kind == "waypoint_track" and "speed_knots" in spec:
        from ..core.geo import KNOT

        spec["speed"] = float(spec.pop("speed_knots")) * KNOT
    return _MOTIONS[kind](**spec)


def _platforms(spec, base: Path, bbox: BoundingBox | None,
               mask: GridMask | None) -> list[Platform]:
    if not isinstance(spec, dict):
        raise ConfigError("each platform must be a mapping with a type.")
    spec = dict(spec)
    kind = _require(spec, "type", "platform")
    spec.pop("type")
    # A deploy: mapping places a fleet; any other value (ArgoFloat's deploy
    # time) is a constructor argument.
    dep = spec.pop("deploy") if isinstance(spec.get("deploy"), dict) else None

    if kind == "custom":
        if dep is not None or "deploy" in spec:
            raise ConfigError("deploy: is not available for custom platforms.")
        allowed = {"motion", "schedule", "instruments", "platform_id"}
        unknown = set(spec) - allowed
        if unknown:
            raise ConfigError(f"unknown key(s) {sorted(unknown)}; custom platforms take "
                              f"{sorted(allowed)}.")
        return [Platform(
            motion=_motion(_require(spec, "motion", "custom platform"), base),
            schedule=_schedule(_require(spec, "schedule", "custom platform")),
            instruments=[_instrument(i) for i in _require(spec, "instruments",
                                                          "custom platform")],
            platform_id=spec.get("platform_id"),
        )]

    try:
        cls = get_platform(kind)
    except KeyError as exc:
        raise ConfigError(str(exc.args[0])) from None
    kwargs = _kwargs(spec)
    if dep is None:
        return [cls(**kwargs)]
    return _deploy(cls, dep, kwargs, bbox, mask)


def _deploy(cls, dep, kwargs, bbox, mask) -> list[Platform]:
    dep = dict(dep)
    id_prefix = dep.pop("id_prefix", None)
    region = _bbox(dep.pop("region"), "deploy.region") if "region" in dep else bbox
    ocean_only = dep.pop("ocean_only", mask is not None)
    if ocean_only and mask is None:
        raise ConfigError("deploy.ocean_only needs region.mask.")
    accept = mask.contains if ocean_only else None

    if "random_in_region" in dep:
        if region is None:
            raise ConfigError("deploy.random_in_region needs a region (lon/lat).")
        n = int(dep.pop("random_in_region"))
        seed = int(dep.pop("seed", 0))
        _no_more(dep)
        return deploy_mod.random_in_region(cls, region, n, seed=seed, accept=accept,
                                           id_prefix=id_prefix, **kwargs)
    if "grid" in dep:
        if region is None:
            raise ConfigError("deploy.grid needs a region (lon/lat).")
        grid = dep.pop("grid")
        _no_more(dep)
        return deploy_mod.regular_grid(cls, region, grid["dlon"], grid["dlat"], accept=accept,
                                       id_prefix=id_prefix, **kwargs)
    if "at" in dep:
        positions = dep.pop("at")
        _no_more(dep)
        return deploy_mod.at_positions(cls, positions, id_prefix=id_prefix, **kwargs)
    raise ConfigError("deploy needs random_in_region: <n>, grid: {dlon, dlat} or at: [[lon, lat], ...].")


def _no_more(dep):
    if dep:
        raise ConfigError(f"deploy: unknown key(s) {sorted(dep)}.")


def _dart(spec, base: Path) -> DartSettings:
    if not isinstance(spec, dict):
        raise ConfigError("dart must be a mapping.")
    unknown = set(spec) - _DART_KEYS
    if unknown:
        raise ConfigError(f"dart: unknown key(s) {sorted(unknown)}; allowed: {sorted(_DART_KEYS)}.")
    try:
        model_output = spec.get("model_output")
        return DartSettings(
            pmo_run_dir=_path(_require(spec, "pmo_run_dir", "dart"), base),
            assimilation_frequency=to_timedelta(_require(spec, "assimilation_frequency", "dart")),
            output_dir=_path(spec.get("output_dir", "obs_out"), base),
            model_output=None if model_output is None else str(_path(model_output, base)),
            state_cache=_path(spec["state_cache"], base) if spec.get("state_cache") else None,
            first_analysis=to_timestamp(spec["first_analysis"]) if spec.get("first_analysis") else None,
            end=to_timestamp(spec["end"]) if spec.get("end") else None,
            output_prefix=str(spec.get("output_prefix", "obs_seq")),
            max_workers=spec.get("max_workers", 1),
            check_obs_kinds=bool(spec.get("check_obs_kinds", True)),
        )
    except ValueError as exc:
        raise ConfigError(f"dart: {exc}") from exc
