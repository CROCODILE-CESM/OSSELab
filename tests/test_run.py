"""run_osse and its checks, and the command line."""

import logging
import textwrap

import pandas as pd
import pytest

from osselab import Mooring, Network, TimeWindow
from osselab.cli import main
from osselab.run import _analysis_span, coverage_report

WINDOW = TimeWindow("2020-01-01", "2020-01-04")


def _net(every="6h"):
    return Network(WINDOW, [Mooring(-140, 0, depths=[10], every=every,
                                    sensors=[("MOORING_TEMPERATURE", 0.1)])])


NML = """\
&perfect_model_obs_nml
   input_state_files = 'perfect_input.nc'
/
&obs_kind_nml
   assimilate_these_obs_types = 'MOORING_TEMPERATURE'
   evaluate_these_obs_types   = 'mooring_salinity', 'null'
/
"""


@pytest.fixture
def pmo_run(tmp_path):
    run = tmp_path / "pmo_run"
    run.mkdir()
    (run / "input.nml").write_text(NML)
    (run / "perfect_input.nc").touch()
    exe = run / "perfect_model_obs"
    exe.write_text("#!/bin/sh\ncp obs_seq.in obs_seq.out\n")
    exe.chmod(0o755)
    return run


# ----------------------------------------------------------------------
# obs_kind_nml
# ----------------------------------------------------------------------


def test_obs_kinds_from_nml(pmo_run):
    pytest.importorskip("f90nml")
    from osselab.run import obs_kinds_from_nml

    assert obs_kinds_from_nml(pmo_run / "input.nml") == {"MOORING_TEMPERATURE",
                                                         "MOORING_SALINITY"}


def test_verify_obs_kinds(pmo_run):
    pytest.importorskip("f90nml")
    from osselab.run import ObsKindError, verify_obs_kinds

    verify_obs_kinds(["MOORING_TEMPERATURE"], pmo_run / "input.nml")
    with pytest.raises(ObsKindError, match=r"\['CTD_TEMPERATURE'\]"):
        verify_obs_kinds(["MOORING_TEMPERATURE", "CTD_TEMPERATURE"], pmo_run / "input.nml")


# ----------------------------------------------------------------------
# Analysis times and coverage
# ----------------------------------------------------------------------


class _Provider:
    def __init__(self, times):
        self.times = [pd.Timestamp(t) for t in times]

    def available_times(self):
        return self.times


def test_span_tiles_window_without_states():
    first, last = _analysis_span(WINDOW, pd.Timedelta("1D"), None, None, None)
    assert first == pd.Timestamp("2020-01-01T12")
    assert last == pd.Timestamp("2020-01-03T12")  # (03T00, 04T00] holds the window end


def test_span_explicit():
    first, last = _analysis_span(WINDOW, pd.Timedelta("1D"), None, "2020-01-02", "2020-01-03")
    assert (first, last) == (pd.Timestamp("2020-01-02"), pd.Timestamp("2020-01-03"))


def test_span_from_states():
    p = _Provider(["2019-12-01", "2020-01-01T12", "2020-01-02T12", "2020-02-01"])
    first, last = _analysis_span(WINDOW, pd.Timedelta("1D"), p, None, None)
    assert (first, last) == (pd.Timestamp("2020-01-01T12"), pd.Timestamp("2020-01-02T12"))


def test_span_no_overlapping_states():
    with pytest.raises(ValueError, match="no model output time"):
        _analysis_span(WINDOW, pd.Timedelta("1D"), _Provider(["2021-01-01"]), None, None)


def test_span_provider_without_times():
    class Silent:
        def available_times(self):
            return None

    with pytest.raises(ValueError, match="cannot list"):
        _analysis_span(WINDOW, pd.Timedelta("1D"), Silent(), None, None)


def test_coverage_all_inside():
    net = _net()
    r = coverage_report(net, "2020-01-01T12", "2020-01-03T12", "1D")
    # the obs at exactly 2020-01-01T00 is on the open lower edge of the first window
    assert r == {"total": len(net), "outside": 1}


def test_coverage_boundaries_and_states():
    net = _net()
    r = coverage_report(net, "2020-01-01", "2020-01-04", "1D",
                        state_times=["2020-01-01", "2020-01-03"])
    # windows (12-31T12, 01T12], (01T12, 02T12], (02T12, 03T12], (03T12, 04T12]
    # 6-hourly obs at 01T00 .. 04T00: 3 + 4 + 4 + 2 in those windows
    assert r["total"] == 13 and r["outside"] == 0
    assert r["no_state"] == 4 + 2


# ----------------------------------------------------------------------
# run_osse with a stand-in perfect_model_obs
# ----------------------------------------------------------------------


def _need_dartobsgen():
    dog = pytest.importorskip("dartobsgen")
    if not hasattr(dog, "NetworkProvider"):
        pytest.skip("dartobsgen without NetworkProvider")
    pytest.importorskip("f90nml")


def test_run_osse(pmo_run, tmp_path):
    _need_dartobsgen()
    from osselab import read_obs_seq, run_osse

    net = _net()
    files = run_osse(net, pmo_run, "1D", output_dir=tmp_path / "out",
                     first_analysis="2020-01-01", end="2020-01-04")
    assert len(files) == 4
    back = pd.concat([read_obs_seq(f) for f in files])
    assert len(back) == len(net)


def test_run_osse_obs_kind_check(pmo_run, tmp_path):
    _need_dartobsgen()
    from osselab import run_osse
    from osselab.run import ObsKindError

    net = Network(WINDOW, [Mooring(-140, 0, depths=[10],
                                   sensors=[("CTD_TEMPERATURE", 0.1)])])
    with pytest.raises(ObsKindError):
        run_osse(net, pmo_run, "1D", output_dir=tmp_path / "out")
    files = run_osse(net, pmo_run, "1D", output_dir=tmp_path / "out", check_obs_kinds=False)
    assert files


def test_run_osse_warns_about_lost_obs(pmo_run, tmp_path, caplog):
    _need_dartobsgen()
    from osselab import run_osse

    with caplog.at_level(logging.WARNING, logger="osselab.run"):
        run_osse(_net(), pmo_run, "1D", output_dir=tmp_path / "out",
                 first_analysis="2020-01-02", end="2020-01-03")
    assert "will not be written" in caplog.text


# ----------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------


def _yaml(tmp_path, pmo_run, sensors="{MOORING_TEMPERATURE: 0.1}"):
    p = tmp_path / "cfg.yaml"
    p.write_text(textwrap.dedent(f"""
        window: {{start: 2020-01-01, end: 2020-01-04}}
        platforms:
          - {{type: mooring, lon: -140, lat: 0, depths: [10], every: 6h,
             sensors: {sensors}}}
        dart:
          pmo_run_dir: {pmo_run}
          assimilation_frequency: 1D
          first_analysis: 2020-01-01
          end: 2020-01-04
          output_dir: out
    """))
    return p


def test_cli_validate(pmo_run, tmp_path, capsys):
    pytest.importorskip("f90nml")
    assert main(["validate", str(_yaml(tmp_path, pmo_run))]) == 0
    out = capsys.readouterr().out
    assert "13 observations from 1 platform(s)" in out
    assert "all obs types are listed" in out


def test_cli_validate_fails_on_obs_kinds(pmo_run, tmp_path, capsys):
    pytest.importorskip("f90nml")
    cfg = _yaml(tmp_path, pmo_run, sensors="{CTD_TEMPERATURE: 0.1}")
    assert main(["validate", str(cfg)]) == 1
    assert "CTD_TEMPERATURE" in capsys.readouterr().err


def test_cli_build_and_obs_seq(pmo_run, tmp_path):
    from osselab import load_table

    cfg = _yaml(tmp_path, pmo_run)
    assert main(["build", str(cfg), "-o", str(tmp_path / "net.csv")]) == 0
    assert len(load_table(tmp_path / "net.csv")) == 13
    assert main(["obs-seq", str(cfg), "-o", str(tmp_path / "obs_seq.in")]) == 0
    assert len(load_table(tmp_path / "obs_seq.in")) == 13


def test_cli_run(pmo_run, tmp_path, capsys):
    _need_dartobsgen()
    assert main(["run", str(_yaml(tmp_path, pmo_run)), "-j", "1"]) == 0
    assert "wrote 4 obs_seq file(s)" in capsys.readouterr().out
    assert len(list((tmp_path / "out").glob("obs_seq.*.out"))) == 4


def test_cli_reports_config_errors(tmp_path, capsys):
    p = tmp_path / "bad.yaml"
    p.write_text("window: {start: 2020-01-01, end: 2020-01-02}\nplatforms: []\n")
    assert main(["validate", str(p)]) == 1
    assert capsys.readouterr().err.startswith("error: platforms must be")


def test_cli_missing_file(tmp_path, capsys):
    assert main(["validate", str(tmp_path / "nope.yaml")]) == 1
    assert "error:" in capsys.readouterr().err
