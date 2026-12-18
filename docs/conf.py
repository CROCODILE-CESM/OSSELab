# Configuration file for the Sphinx documentation builder.
# https://www.sphinx-doc.org/en/master/usage/configuration.html

from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

# -- Project information -----------------------------------------------------

project = "OSSELab"
copyright = "2026, University Corporation for Atmospheric Research"
author = "Data Assimilation Research Section"

try:
    release = version("osselab")
except PackageNotFoundError:  # docs built without the package installed
    release = "0.0.0.dev0"
version = release

# -- General configuration ---------------------------------------------------

extensions = [
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinx_gallery.gen_gallery",
]

exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# -- sphinx-gallery ----------------------------------------------------------
# The scripts in ../examples become the pages in gallery/ (generated, not in
# git).  Only files named plot_*.py are run; the others are shown as code.

sphinx_gallery_conf = {
    "examples_dirs": "../examples",
    "gallery_dirs": "gallery",
    "filename_pattern": r"/plot_",
    "within_subsection_order": "FileNameSortKey",
    "remove_config_comments": True,
    "matplotlib_animations": (True, "jshtml"),
    "reference_url": {"osselab": None},
    "default_thumb_file": str(Path(__file__).parent / "_static" / "gallery" / "map.png"),
}

# -- MyST --------------------------------------------------------------------

myst_enable_extensions = [
    "colon_fence",
    "deflist",
    "substitution",
    "attrs_inline",
]
myst_heading_anchors = 3

# -- autodoc / autosummary ---------------------------------------------------

autosummary_generate = True
autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_default_options = {
    "members": True,
    "undoc-members": False,
    "show-inheritance": True,
}

# Add heavy optional dependencies here if the docs build should not need them.
autodoc_mock_imports = []

# The docstrings are NumPy style.
napoleon_google_docstring = False
napoleon_numpy_docstring = True
napoleon_use_param = True
napoleon_use_rtype = True

# -- intersphinx -------------------------------------------------------------

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable", None),
}

# -- HTML output -------------------------------------------------------------

html_theme = "pydata_sphinx_theme"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_title = "OSSELab"
html_show_sourcelink = False
html_use_index = False

html_theme_options = {
    "github_url": "https://github.com/CROCODILE-CESM/OSSELab",
    "icon_links": [
        {
            "name": "DART documentation",
            "url": "https://docs.dart.ucar.edu/en/latest/",
            "icon": "fa-solid fa-book",
        },
    ],
    "navbar_start": ["navbar-logo"],
    "navbar_align": "content",
    "show_toc_level": 2,
    "show_nav_level": 1,
    "use_edit_page_button": True,
    "footer_start": ["copyright"],
    "footer_end": ["theme-version"],
    "announcement": "Welcome to the OSSELab documentation! 🚀",
}

html_context = {
    "github_user": "CROCODILE-CESM",
    "github_repo": "OSSELab",
    "github_version": "main",
    "doc_path": "docs",
    "default_mode": "auto",
}

# Warn about references that cannot be resolved (the docs CI builds with -W).
nitpicky = False
