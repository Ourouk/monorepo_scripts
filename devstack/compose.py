"""Compose file discovery.

Everything is derived from the compose file named in the config: profiles and
their services come straight from each service's `profiles:` key. A service may
belong to several profiles; services without a `profiles:` key run under any
profile (they are joined into every discovered profile). Nothing is hardcoded.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import yaml

from .config import get_config


@dataclass
class Stack:
    name: str
    profiles: list[str]
    profile_services: dict[str, list[str]]
    buildable_services: set[str]


def derive_profiles(compose: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Return (ordered profile names, profile -> services) from the compose file."""
    services = compose.get("services", {})
    profile_services: dict[str, list[str]] = {}
    unprofiled: list[str] = []
    for svc, cfg in services.items():
        profs = cfg.get("profiles") or []
        if profs:
            for prof in profs:
                profile_services.setdefault(prof, []).append(svc)
        else:
            unprofiled.append(svc)
    if profile_services:
        for prof in profile_services:
            profile_services[prof].extend(unprofiled)
    else:
        profile_services["default"] = unprofiled or list(services)
    return list(profile_services), profile_services


def buildable_services(compose: dict) -> set[str]:
    """Service names that define a `build:` section (i.e. can be built)."""
    return {svc for svc, cfg in compose.get("services", {}).items() if "build" in cfg}


def profile_has_buildable(stack: Stack, profile: str) -> bool:
    """True when a profile contains at least one service with a `build:` key."""
    return any(svc in stack.buildable_services for svc in stack.profile_services[profile])


def load_stack() -> Stack:
    cfg = get_config()
    with open(cfg.compose_file, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    profiles, profile_services = derive_profiles(data)
    name = (
        data.get("name")
        or os.path.splitext(os.path.basename(cfg.compose_file))[0]
    ).upper()
    return Stack(
        name=name,
        profiles=profiles,
        profile_services=profile_services,
        buildable_services=buildable_services(data),
    )
