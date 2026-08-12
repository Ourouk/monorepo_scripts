"""Unit tests for docker state parsing (subprocess monkeypatched, no daemon)."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass

import pytest

from devstack.config import Config
from devstack.docker import DockerError, fetch_states


@dataclass
class FakeResult:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def _cfg() -> Config:
    return Config(
        config_path="/x/stack.yaml",
        compose_file="/x/docker-compose.yml",
        env_file=None,
        port_clash_message="clash",
        refresh_interval=5.0,
        hosts=None,
        recreate_after_build=False,
    )


def test_fetch_states_json_lines(monkeypatch) -> None:
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: FakeResult(0, stdout='{"Service":"api","State":"running","Status":"Up 2 hours","Health":"healthy"}\n')
    )
    states = fetch_states(_cfg(), ["dev"])
    s = states["api"]
    assert s.state == "running"
    assert s.health == "healthy"


def test_fetch_states_json_array(monkeypatch) -> None:
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **k: FakeResult(0, stdout='[{"Service":"db","State":"exited","Status":"Exited (0) 1 hour ago"}]'),
    )
    states = fetch_states(_cfg(), ["dev"])
    assert states["db"].state == "exited"


def test_fetch_states_raises_on_nonzero_exit(monkeypatch) -> None:
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: FakeResult(1, stderr="daemon down")
    )
    with pytest.raises(DockerError, match="daemon down"):
        fetch_states(_cfg(), ["dev"])


def test_fetch_states_raises_on_unparseable_array(monkeypatch) -> None:
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: FakeResult(0, stdout="[broken")
    )
    with pytest.raises(DockerError):
        fetch_states(_cfg(), ["dev"])
