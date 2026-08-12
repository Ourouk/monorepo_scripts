"""Configuration loading for devstack.

Reads `stack.yaml` (or `$STACK_CONFIG`) into a typed `Config`. Only
non-derivable settings live here: the compose file path, an optional env file,
the port-clash warning, the dashboard refresh interval, and the optional
`hosts:` block. Profiles and services are derived from the compose file itself
(see `compose.py`), never configured here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(ROOT, os.environ.get("STACK_CONFIG", "stack.yaml"))


@dataclass
class Config:
    config_path: str
    compose_file: str
    env_file: str | None
    port_clash_message: str
    refresh_interval: float
    hosts: dict | None
    recreate_after_build: bool


def load_config(path: str = CONFIG_FILE) -> Config:
    with open(path, encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    hosts = raw.get("hosts")
    if hosts is not None:
        if not isinstance(hosts, dict):
            raise ValueError("'hosts' must be a mapping")
        if not hosts.get("target_ip"):
            raise ValueError("'hosts.target_ip' is required when 'hosts' is configured")
        entries = hosts.get("entries")
        if (
            not isinstance(entries, list)
            or not entries
            or not all(isinstance(e, str) and e.strip() for e in entries)
        ):
            raise ValueError("'hosts.entries' must be a non-empty list of strings")
    return Config(
        config_path=path,
        compose_file=os.path.join(ROOT, raw["compose_file"]),
        env_file=os.path.join(ROOT, raw["env_file"]) if raw.get("env_file") else None,
        port_clash_message=raw["port_clash"]["message"],
        refresh_interval=float(raw.get("refresh_interval", 5)),
        hosts=hosts,
        recreate_after_build=bool(raw.get("recreate_after_build", False)),
    )


_config: Config | None = None


def get_config() -> Config:
    global _config
    if _config is None:
        _config = load_config()
    return _config
