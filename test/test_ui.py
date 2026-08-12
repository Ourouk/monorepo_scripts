"""Unit tests for pure UI logic: status styling and menu structure."""

from __future__ import annotations

from devstack.compose import Stack
from devstack.config import Config
from devstack.navigation import back_to_main, enter_profile, menu_entries
from devstack.state import AppContext, AppState, ContainerState
from devstack.ui.styles import service_status


def _stack() -> Stack:
    return Stack(
        name="MYSTACK",
        profiles=["dev", "e2e"],
        profile_services={"dev": ["api", "db"], "e2e": ["e2e-api"]},
        buildable_services={"api"},
    )


def _ctx(hosts=None) -> AppContext:
    cfg = Config(
        config_path="/x/stack.yaml",
        compose_file="/x/docker-compose.yml",
        env_file=None,
        port_clash_message="clash",
        refresh_interval=5.0,
        hosts=hosts,
        recreate_after_build=False,
    )
    return AppContext(cfg=cfg, stack=_stack(), state=AppState())


def test_service_status_markers() -> None:
    assert service_status(None)[0] == "[dim]○[/dim]"
    assert service_status(ContainerState(state="running", health="healthy"))[0] == "[green]●[/green]"
    assert service_status(ContainerState(state="running", health="unhealthy"))[0] == "[red]●[/red]"
    assert service_status(ContainerState(state="running", health=""))[0] == "[green]●[/green]"
    assert service_status(ContainerState(state="exited", status="Exited (1)"))[0] == "[red]●[/red]"


def test_main_menu_lists_profiles_and_global_actions() -> None:
    keys = {entry[0] for entry in menu_entries(_ctx(), "main")}
    assert keys == {"1", "2", "r", "x", "q"}


def test_main_menu_hosts_entry_only_when_configured() -> None:
    plain = {entry[0] for entry in menu_entries(_ctx(), "main")}
    assert "h" not in plain
    with_hosts = {entry[0] for entry in menu_entries(_ctx(hosts={"target_ip": "127.0.0.1", "entries": ["api.local"]}), "main")}
    assert "h" in with_hosts


def test_main_menu_open_urls_only_when_hosts_injected(monkeypatch) -> None:
    monkeypatch.setattr("devstack.navigation.hosts_injected", lambda project: True)
    ctx = _ctx(hosts={"target_ip": "127.0.0.1", "entries": ["api.local"]})
    keys = {entry[0] for entry in menu_entries(ctx, "main")}
    assert "o" in keys


def test_main_menu_no_open_urls_when_not_injected(monkeypatch) -> None:
    monkeypatch.setattr("devstack.navigation.hosts_injected", lambda project: False)
    ctx = _ctx(hosts={"target_ip": "127.0.0.1", "entries": ["api.local"]})
    keys = {entry[0] for entry in menu_entries(ctx, "main")}
    assert "o" not in keys


def test_profile_menu_with_build_action() -> None:
    entries = menu_entries(_ctx(), "profile:dev")
    keys = {entry[0] for entry in entries}
    assert keys == {"l", "r", "s", "d", "b"}


def test_profile_menu_without_build_action() -> None:
    keys = {entry[0] for entry in menu_entries(_ctx(), "profile:e2e")}
    assert keys == {"l", "r", "s", "b"}


def test_hosts_menu() -> None:
    # The hosts sub-menu is reached via enter_profile("hosts"), so the level is
    # "profile:hosts", not "hosts". The entries read the hosts config, so it
    # must be configured.
    ctx = _ctx(hosts={"target_ip": "127.0.0.1", "entries": ["api.local"]})
    keys = {entry[0] for entry in menu_entries(ctx, "profile:hosts")}
    assert keys == {"a", "d", "b"}


def test_navigation_transitions() -> None:
    ctx = _ctx()
    assert ctx.state.menu_level == "main"
    enter_profile(ctx, "dev")
    assert ctx.state.menu_level == "profile:dev"
    back_to_main(ctx)
    assert ctx.state.menu_level == "main"
