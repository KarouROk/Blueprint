"""Smoke tests for the initial Python package."""

import re

from blueprint import __version__


def test_package_exposes_a_valid_version() -> None:
    """The package can be imported and exposes a valid release version."""
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)

