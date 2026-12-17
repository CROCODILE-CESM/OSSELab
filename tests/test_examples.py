"""The guide's example platforms (docs/examples/my_platforms.py) and YAML imports."""

import textwrap
from pathlib import Path

import numpy as np
import pytest

from osselab import load_config
from osselab.core.geo import gc_distance
from osselab.io.config import ConfigError, config_from_dict

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "examples"


def _cfg(tmp_path, platforms, extra=""):
    p = tmp_path / "cfg.yaml"
    p.write_text(textwrap.dedent(f"""\
        imports: [{EXAMPLES / 'my_platforms.py'}]
        window: {{start: 2020-01-01, end: 2020-01-03}}
        platforms:
        """) + textwrap.indent(textwrap.dedent(platforms), "  ") + extra)
    return load_config(p)


def test_wave_glider(tmp_path):
    net = _cfg(tmp_path, """\
        - {type: wave_glider, lon: -80, lat: 9, radius: 1000, burst_every: 1D}
    """).network
    t = net.generate()
    # 2-hour bursts of 10-minute samples, starting each day: days 1, 2 and the end instant.
    assert len(t) == 12 + 12 + 1
    r = gc_distance(-80.0, 9.0, t["longitude"].to_numpy(), t["latitude"].to_numpy())
    assert np.allclose(r, 1000.0, rtol=1e-3)
    trk = net.tracks("1h")
    assert np.allclose(gc_distance(-80.0, 9.0, trk["longitude"].to_numpy(),
                                   trk["latitude"].to_numpy()), 1000.0, rtol=1e-3)


def test_profiling_mooring(tmp_path):
    net = _cfg(tmp_path, """\
        - {type: profiling_mooring, lon: -80, lat: 9, profile_depths: [10, 50, 100]}
    """).network
    t = net.generate()
    fixed = t[(t["vertical"] == 10) & (t["time"].dt.hour != 6)]
    assert len(fixed) == 49 - 2  # hourly, less the two 06:00 profile times
    prof = t[t["time"].dt.hour == 6]
    assert len(prof) == 2 * (1 + 3 + 3)  # two days: fixed sensor + T and S at 3 depths


def test_seed_changes_start_angle(tmp_path):
    a = _cfg(tmp_path, "- {type: wave_glider, lon: -80, lat: 9}\n", "seed: 1\n").network
    b = _cfg(tmp_path, "- {type: wave_glider, lon: -80, lat: 9}\n", "seed: 2\n").network
    assert not np.allclose(a.generate()["longitude"], b.generate()["longitude"])


def test_imports_errors(tmp_path):
    base = {"window": {"start": "2020-01-01", "end": "2020-01-02"},
            "platforms": [{"type": "mooring", "lon": 0, "lat": 0}]}
    with pytest.raises(ConfigError, match="not found"):
        config_from_dict({**base, "imports": ["nope.py"]}, base_dir=tmp_path)
    with pytest.raises(ConfigError, match="could not import 'no_such_module_xyz'"):
        config_from_dict({**base, "imports": ["no_such_module_xyz"]})
    (tmp_path / "broken_platforms.py").write_text("raise RuntimeError('boom')\n")
    with pytest.raises(ConfigError, match="boom"):
        config_from_dict({**base, "imports": ["broken_platforms.py"]}, base_dir=tmp_path)


def test_parallel_run_with_imported_platforms(tmp_path):
    """Workers must be able to unpickle platforms from an imported file."""
    dog = pytest.importorskip("dartobsgen")
    if not hasattr(dog, "NetworkProvider"):
        pytest.skip("dartobsgen without NetworkProvider")
    pytest.importorskip("f90nml")
    run = tmp_path / "pmo_run"
    run.mkdir()
    (run / "input.nml").write_text(
        "&perfect_model_obs_nml\n   input_state_files = 'perfect_input.nc'\n/\n"
        "&obs_kind_nml\n   evaluate_these_obs_types = 'DRIFTER_TEMPERATURE'\n/\n")
    (run / "perfect_input.nc").touch()
    exe = run / "perfect_model_obs"
    exe.write_text("#!/bin/sh\ncp obs_seq.in obs_seq.out\n")
    exe.chmod(0o755)
    cfg = _cfg(tmp_path, "- {type: wave_glider, lon: -80, lat: 9}\n", textwrap.dedent(f"""\
        dart:
          pmo_run_dir: {run}
          assimilation_frequency: 1D
          first_analysis: 2020-01-01T12
          end: 2020-01-02T12
          output_dir: {tmp_path / 'out'}
          max_workers: 2
        """))
    files = cfg.run()
    assert len(files) == 2
    from osselab import read_obs_seq

    # 01T00 is on the first window's open edge; 03T00 is in the second.
    assert sum(len(read_obs_seq(f)) for f in files) == 11 + 12 + 1
