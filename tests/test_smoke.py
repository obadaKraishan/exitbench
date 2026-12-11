"""Smoke test: the package imports, and its version matches the installed package's metadata."""

from importlib.metadata import version

import exitbench


def test_version() -> None:
    assert exitbench.__version__ == "0.0.1"
    assert version("exitbench") == exitbench.__version__
