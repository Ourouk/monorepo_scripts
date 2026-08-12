"""Unit tests for stack.yaml loading and validation."""

from __future__ import annotations

import pytest
import yaml

from devstack.config import load_config


def _write(tmp_path, **overrides) -> str:
    raw = {
        "compose_file": "stack.yaml",
        "port_clash": {"message": "clash"},
    }
    raw.update(overrides)
    path = tmp_path / "stack.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    return str(path)


def test_load_config_defaults(tmp_path) -> None:
    cfg = load_config(_write(tmp_path))
    assert cfg.compose_file.endswith("stack.yaml")
    assert cfg.env_file is None
    assert cfg.refresh_interval == 5.0
    assert cfg.hosts is None
    assert cfg.port_clash_message == "clash"


def test_load_config_with_hosts(tmp_path) -> None:
    cfg = load_config(
        _write(tmp_path, hosts={"target_ip": "127.0.0.1", "entries": ["api.local"]})
    )
    assert cfg.hosts["target_ip"] == "127.0.0.1"
    assert cfg.hosts["entries"] == ["api.local"]


def test_load_config_recreate_after_build_defaults_to_false(tmp_path) -> None:
    cfg = load_config(_write(tmp_path))
    assert cfg.recreate_after_build is False


def test_load_config_recreate_after_build_opt_in(tmp_path) -> None:
    cfg = load_config(_write(tmp_path, recreate_after_build=True))
    assert cfg.recreate_after_build is True


@pytest.mark.parametrize(
    "hosts",
    [
        "not-a-mapping",
        {},
        {"target_ip": "127.0.0.1"},
        {"target_ip": "127.0.0.1", "entries": []},
        {"target_ip": "127.0.0.1", "entries": [""]},
        {"target_ip": "127.0.0.1", "entries": [42]},
    ],
)
def test_load_config_rejects_bad_hosts(tmp_path, hosts) -> None:
    with pytest.raises(ValueError):
        load_config(_write(tmp_path, hosts=hosts))


def test_load_config_missing_file(tmp_path) -> None:
    with pytest.raises(OSError):
        load_config(str(tmp_path / "absent.yaml"))
