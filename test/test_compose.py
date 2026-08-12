"""Unit tests for compose-file profile/service derivation (no Docker)."""

from __future__ import annotations

from devstack.compose import Stack, buildable_services, derive_profiles, profile_has_buildable


def test_derive_profiles_groups_services_by_profile() -> None:
    compose = {
        "services": {
            "db": {"profiles": ["dev"]},
            "api": {"profiles": ["dev", "e2e"]},
            "worker": {"profiles": ["e2e"]},
        }
    }
    profiles, mapping = derive_profiles(compose)
    assert profiles == ["dev", "e2e"]
    assert mapping == {"dev": ["db", "api"], "e2e": ["api", "worker"]}


def test_derive_profiles_joins_unprofiled_services_into_every_profile() -> None:
    compose = {
        "services": {
            "proxy": {},  # no profiles key → runs under any profile
            "api": {"profiles": ["dev"]},
        }
    }
    _, mapping = derive_profiles(compose)
    assert mapping == {"dev": ["api", "proxy"]}


def test_derive_profiles_default_profile_when_none_declared() -> None:
    compose = {"services": {"proxy": {}, "api": {}}}
    profiles, mapping = derive_profiles(compose)
    assert profiles == ["default"]
    assert mapping == {"default": ["proxy", "api"]}


def test_derive_profiles_default_with_empty_services() -> None:
    profiles, mapping = derive_profiles({"services": {}})
    assert profiles == ["default"]
    assert mapping == {"default": []}


def test_buildable_services() -> None:
    compose = {
        "services": {
            "db": {"image": "postgres"},
            "api": {"build": {"context": "."}},
        }
    }
    assert buildable_services(compose) == {"api"}


def test_profile_has_buildable() -> None:
    stack = Stack(
        name="X",
        profiles=["dev", "e2e"],
        profile_services={"dev": ["db", "api"], "e2e": ["db"]},
        buildable_services={"api"},
    )
    assert profile_has_buildable(stack, "dev")
    assert not profile_has_buildable(stack, "e2e")
