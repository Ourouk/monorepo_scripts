"""Shared fixtures for the devstack/hostsctl test suite.

Tests never touch a real Docker daemon or the real /etc/hosts: everything is
unit-tested against in-memory structures, monkeypatched subprocesses and temp
files.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def hostsctl() -> ModuleType:
    """The stdlib-only hostctl helper, loaded from source (it is not a package)."""
    path = REPO_ROOT / "hostctl" / "hostsctl.py"
    spec = importlib.util.spec_from_file_location("hostsctl", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["hostsctl"] = module
    spec.loader.exec_module(module)
    return module
