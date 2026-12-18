"""Example data files, and the gallery examples that use them."""

import runpy
from pathlib import Path

import pytest

import osselab as ol
from osselab.data import example_data_files, get_example_data

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
GALLERY_SCRIPTS = sorted(EXAMPLES.glob("*/plot_*.py"))


def test_example_data_files_lists_the_mask():
    assert "panama_static.nc" in example_data_files()
    assert get_example_data("panama_static.nc").is_file()


def test_unknown_example_data_file():
    with pytest.raises(FileNotFoundError, match="panama_static.nc"):
        get_example_data("nope.nc")


def test_panama_mask_loads():
    pytest.importorskip("xarray")
    mask = ol.GridMask.from_netcdf(get_example_data("panama_static.nc"))
    assert mask.shape == (60, 60)
    assert mask.contains(-79.5, 7.5)       # open ocean south of Panama
    assert not mask.contains(-80.5, 8.5)   # the isthmus


def test_gallery_scripts_found():
    assert len(GALLERY_SCRIPTS) >= 8


@pytest.mark.filterwarnings("ignore:Animation was deleted without rendering")
@pytest.mark.parametrize("script", GALLERY_SCRIPTS, ids=lambda p: p.name)
def test_gallery_example_runs(script, tmp_path, monkeypatch):
    """Every gallery example that the docs build runs also runs here."""
    pytest.importorskip("xarray")
    plt = pytest.importorskip("matplotlib.pyplot")
    monkeypatch.chdir(tmp_path)
    try:
        runpy.run_path(str(script), run_name="__main__")
    finally:
        plt.close("all")
