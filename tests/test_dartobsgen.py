"""Network as a dartobsgen NetworkProvider.

Skipped unless dartobsgen (with NetworkProvider) is installed.  The
end-to-end test uses a stand-in perfect_model_obs that copies obs_seq.in to
obs_seq.out, so no DART build is needed.
"""

import logging
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

dartobsgen = pytest.importorskip("dartobsgen")
if not hasattr(dartobsgen, "NetworkProvider"):
    pytest.skip("dartobsgen without NetworkProvider", allow_module_level=True)

from osselab import Every, Instrument, Mooring, Network, Platform, Stationary, TimeWindow

WINDOW = TimeWindow("2020-01-01", "2020-01-04")


def _net():
    return Network(
        WINDOW,
        [Mooring(-140, 0, depths=[10], every="6h"), Mooring(200, 5, depths=[10], every="6h")],
    )


def _windows(first, n, freq):
    half = freq / 2
    return [(first + i * freq - half, first + i * freq + half, first + i * freq)
            for i in range(n)]


def test_network_is_a_provider():
    assert isinstance(_net(), dartobsgen.NetworkProvider)


def test_each_obs_in_exactly_one_window():
    net = _net()
    freq = timedelta(days=1)
    total = 0
    for date0, date1, ref in _windows(datetime(2020, 1, 1), 5, freq):
        entries = net.entries_for_window(date0, date1, ref, ref_is_state_time=False)
        for e in entries:
            t = ref + e.time_offset
            assert date0 < t <= date1
        total += len(entries)
    # windows cover (2019-12-31T12, 2020-01-05T12], so every obs is somewhere
    assert total == len(net)


def test_boundary_belongs_to_earlier_window():
    net = _net()
    # 2020-01-01T12 is a sample time and a window boundary
    early = net.entries_for_window(
        datetime(2020, 1, 1), datetime(2020, 1, 1, 12), datetime(2020, 1, 1, 6),
        ref_is_state_time=False,
    )
    late = net.entries_for_window(
        datetime(2020, 1, 1, 12), datetime(2020, 1, 2), datetime(2020, 1, 1, 18),
        ref_is_state_time=False,
    )
    assert max(datetime(2020, 1, 1, 6) + e.time_offset for e in early) == datetime(2020, 1, 1, 12)
    assert min(datetime(2020, 1, 1, 18) + e.time_offset for e in late) > datetime(2020, 1, 1, 12)


def test_offsets_relative_to_ref_time():
    entries = _net().entries_for_window(
        datetime(2020, 1, 1, 12), datetime(2020, 1, 2, 12), datetime(2020, 1, 2),
        ref_is_state_time=False,
    )
    offsets = sorted({e.time_offset for e in entries})
    assert offsets == [timedelta(hours=h) for h in (-6, 0, 6, 12)]


def test_state_time_collapses_offsets_and_logs(caplog):
    with caplog.at_level(logging.INFO, logger="osselab.network"):
        entries = _net().entries_for_window(
            datetime(2020, 1, 1, 12), datetime(2020, 1, 2, 12), datetime(2020, 1, 2),
            ref_is_state_time=True,
        )
    assert entries and all(e.time_offset == timedelta(0) for e in entries)
    assert "time shift max 0 days 12:00:00" in caplog.text


def test_longitudes_in_dartobsgen_range():
    entries = _net().entries_for_window(
        datetime(2020, 1, 1), datetime(2020, 1, 2), datetime(2020, 1, 1, 12),
        ref_is_state_time=False,
    )
    assert {e.lon for e in entries} == {-140.0, -160.0}


def test_empty_window():
    assert _net().entries_for_window(
        datetime(2021, 1, 1), datetime(2021, 1, 2), datetime(2021, 1, 1, 12),
        ref_is_state_time=False,
    ) == []


@pytest.fixture
def pmo_run(tmp_path):
    run = tmp_path / "pmo_run"
    run.mkdir()
    (run / "input.nml").write_text(
        "&perfect_model_obs_nml\n   input_state_files = 'perfect_input.nc'\n/\n"
    )
    (run / "perfect_input.nc").touch()
    exe = run / "perfect_model_obs"
    exe.write_text("#!/bin/sh\ncp obs_seq.in obs_seq.out\n")
    exe.chmod(0o755)
    return run


def test_end_to_end_through_perfect_model_source(pmo_run, tmp_path):
    pytest.importorskip("f90nml")
    from osselab import read_obs_seq

    sst = Instrument("SATELLITE_BLENDED_SST", "surface (m)", 0.0, 0.3)
    net = Network(
        WINDOW,
        [Mooring(-140, 0, depths=[10], every="3h"),
         Platform(Stationary(170, -5), Every("1h"), [sst], platform_id="sst-site")],
    )
    cfg = dartobsgen.ObsGenConfig(
        first_analysis=datetime(2020, 1, 1), end=datetime(2020, 1, 4),
        lat_min=-90, lat_max=90, lon_min=-180, lon_max=180,
        obs_types=["MOORING_TEMPERATURE", "MOORING_SALINITY", "SATELLITE_BLENDED_SST"],
        assimilation_frequency=timedelta(days=1), output_dir=str(tmp_path / "out"),
    )
    source = dartobsgen.PerfectModelSource(pmo_run_dir=str(pmo_run), obs_network=net)
    files = dartobsgen.generate_obs_sequences(cfg, source, max_workers=1)

    assert len(files) == 4
    back = pd.concat([read_obs_seq(f) for f in files], ignore_index=True)
    orig = net.generate()
    assert len(back) == len(orig)
    key = ["time", "type", "longitude"]
    a = orig.sort_values(key).reset_index(drop=True)
    b = back.sort_values(key).reset_index(drop=True)
    assert (a["time"] == b["time"]).all()
    assert (a["type"] == b["type"]).all()
    assert np.allclose(a["longitude"], b["longitude"])
