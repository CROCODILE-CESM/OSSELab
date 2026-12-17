"""Run a network through DART's ``perfect_model_obs``, via dartobsgen.

:func:`run_osse` writes one obs_seq file per assimilation window, with
values from the nature run.  Before running it checks the two problems that
otherwise fail silently, as missing values or missing files:

* obs types in the network that ``obs_kind_nml`` does not list, which
  ``perfect_model_obs`` gives a missing value and QC 1000;
* observations that fall in no assimilation window, or in a window with no
  model state, which are never written.

Needs dartobsgen (with ``NetworkProvider``) and f90nml.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

import numpy as np
import pandas as pd

from .core.window import to_timedelta, to_timestamp, window_index
from .network import BaseNetwork

log = logging.getLogger(__name__)


class ObsKindError(ValueError):
    """The network uses obs types ``perfect_model_obs`` will not compute."""


def _dartobsgen():
    try:
        import dartobsgen
    except ImportError as exc:
        raise ImportError(
            "running perfect_model_obs needs dartobsgen: pip install 'osselab[dartobsgen]'"
        ) from exc
    if not hasattr(dartobsgen, "NetworkProvider"):
        raise ImportError(
            "this dartobsgen has no NetworkProvider; install a version that does."
        )
    return dartobsgen


def obs_kinds_from_nml(nml_path) -> set[str]:
    """Obs types ``obs_kind_nml`` asks DART to assimilate or evaluate.

    ``perfect_model_obs`` computes values only for these.
    """
    import f90nml

    group = f90nml.read(str(nml_path)).get("obs_kind_nml", {})
    kinds: set[str] = set()
    for key in ("assimilate_these_obs_types", "evaluate_these_obs_types"):
        value = group.get(key) or []
        if isinstance(value, str):
            value = [value]
        kinds.update(v.strip().upper() for v in value if v and v.strip().lower() != "null")
    return kinds


def verify_obs_kinds(obs_types, nml_path) -> None:
    """Raise :class:`ObsKindError` if ``obs_kind_nml`` misses any of *obs_types*."""
    listed = obs_kinds_from_nml(nml_path)
    missing = sorted(set(obs_types) - listed)
    if missing:
        raise ObsKindError(
            f"perfect_model_obs will give missing values (QC 1000) for {missing}: "
            f"they are not in assimilate_these_obs_types or evaluate_these_obs_types "
            f"in {nml_path}.  Add them there (evaluate is enough), change the "
            "network's sensors, or turn the check off: check_obs_kinds: false in the "
            "YAML dart: section, check_obs_kinds=False in run_osse."
        )


def _analysis_span(window, freq, provider, first_analysis, end):
    """First and last analysis times, from the arguments or the model states."""
    if first_analysis is not None and end is not None:
        return to_timestamp(first_analysis), to_timestamp(end)
    half = freq / 2
    times = provider.available_times() if provider is not None else None
    if provider is not None and times is None:
        raise ValueError(
            "the state provider cannot list its states; give first_analysis and end."
        )
    if times is not None:
        # Analysis times sit on model output times whose window overlaps ours.
        times = [pd.Timestamp(t) for t in times]
        usable = [t for t in times if t + half > window.start and t - half < window.end]
        if not usable:
            raise ValueError(
                f"no model output time lies within half a window of {window}; "
                f"the model output covers {times[0]} to {times[-1]}."
            )
        first = usable[0] if first_analysis is None else to_timestamp(first_analysis)
        last = usable[-1] if end is None else to_timestamp(end)
        return first, last
    # No states: windows tile the network window, the first starting at its start.
    first = window.start + half if first_analysis is None else to_timestamp(first_analysis)
    if end is not None:
        return first, to_timestamp(end)
    # Fewest windows whose last one reaches the window end: last + half >= end.
    n = max(int(np.ceil((window.end - half - first) / freq)), 0)
    return first, first + n * freq


def coverage_report(network: BaseNetwork, first_analysis, end, freq,
                    state_times=None) -> dict[str, int]:
    """Count observations that each window will, or will not, write.

    Returns a dict with ``total``, ``outside`` (in no window) and
    ``no_state`` (in a window with no model state; only when *state_times*
    is given).  Windows are ``(T - freq/2, T + freq/2]``.
    """
    freq = to_timedelta(freq)
    first, end = to_timestamp(first_analysis), to_timestamp(end)
    n_windows = (end - first) // freq + 1
    k = window_index(network.generate()["time"].to_numpy(), first, freq)
    inside = (k >= 0) & (k < n_windows)
    report = {"total": len(k), "outside": int((~inside).sum())}
    if state_times is not None:
        s_k = window_index(np.array([pd.Timestamp(t).to_datetime64() for t in state_times],
                                    dtype="datetime64[ns]"), first, freq)
        has_state = np.isin(k, s_k[s_k >= 0])
        report["no_state"] = int((inside & ~has_state).sum())
    return report


def run_osse(
    network: BaseNetwork,
    pmo_run_dir,
    assimilation_frequency,
    *,
    output_dir="obs_out",
    model_output=None,
    state_provider=None,
    state_cache="state_cache",
    first_analysis=None,
    end=None,
    output_prefix: str = "obs_seq",
    max_workers: int | None = 1,
    check_obs_kinds: bool = True,
) -> list[str]:
    """Write one obs_seq per assimilation window, with values from the nature run.

    Parameters
    ----------
    network : Network or TableNetwork
    pmo_run_dir : path
        Directory holding ``perfect_model_obs``, its ``input.nml`` and every
        file the namelist names (see dartobsgen's ``PerfectModelSource``).
    assimilation_frequency : timedelta-like
        Window width and spacing between analysis times, e.g. ``"1D"``.
    output_dir : path
        Where the obs_seq files go.
    model_output : str, optional
        MOM6 output (a file or a glob) to slice into one state per window
        with dartobsgen's ``MOM6StateProvider``.  Observations are then
        placed at each state's valid time.
    state_provider : dartobsgen ModelStateProvider, optional
        Any other state provider; overrides ``model_output``.
    state_cache : path
        Where ``MOM6StateProvider`` writes its single-time state files.
    first_analysis, end : datetime-like, optional
        First and last analysis times.  By default they come from the model
        output times inside the network window, or, with no model output,
        windows are laid end to end from the network window's start.
    output_prefix : str
        Output files are ``{output_prefix}.{YYYY-MM-DD-SSSSS}.out``.
    max_workers : int or None
        Parallel windows; ``None`` for all CPUs.
    check_obs_kinds : bool
        Fail early if ``obs_kind_nml`` misses an obs type in the network.

    Returns
    -------
    list[str]
        The obs_seq files written.
    """
    dog = _dartobsgen()
    pmo_run_dir = Path(pmo_run_dir)
    nml = pmo_run_dir / "input.nml"
    freq = to_timedelta(assimilation_frequency)
    obs_types = network.obs_types()
    if not obs_types:
        raise ValueError("the network has no observations.")

    if check_obs_kinds:
        verify_obs_kinds(obs_types, nml)

    provider = state_provider
    if provider is None and model_output is not None:
        provider = dog.MOM6StateProvider(
            str(model_output), cache_dir=str(state_cache),
            required_vars=dog.state_vars_from_nml(str(nml)),
        )

    first, last = _analysis_span(network.window, freq, provider, first_analysis, end)
    state_times = provider.available_times() if provider is not None else None
    report = coverage_report(network, first, last, freq, state_times)
    lost = report["outside"] + report.get("no_state", 0)
    if lost:
        log.warning(
            "%d of %d observations will not be written: %d fall in no window "
            "(analysis times %s to %s, every %s)%s.",
            lost, report["total"], report["outside"], first, last, freq,
            f", {report['no_state']} in windows with no model state" if report.get("no_state")
            else "",
        )

    config = dog.ObsGenConfig(
        first_analysis=first.to_pydatetime(),
        end=last.to_pydatetime(),
        lat_min=-90.0, lat_max=90.0, lon_min=-180.0, lon_max=180.0,
        obs_types=obs_types,
        assimilation_frequency=freq.to_pytimedelta(),
        output_dir=os.fspath(output_dir),
        output_prefix=output_prefix,
    )
    source = dog.PerfectModelSource(
        pmo_run_dir=str(pmo_run_dir), obs_network=network, state_provider=provider,
    )
    return dog.generate_obs_sequences(config, source, max_workers=max_workers)
