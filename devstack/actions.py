"""Compose actions: launch / relaunch / stop / build profiles and restart services."""

from __future__ import annotations

from . import docker
from .compose import Stack
from .config import Config
from .console import console
from .docker import DockerError, compose_for, fetch_states, running_services
from .input import choose, confirm
from .state import AppContext, ContainerState


def _profile_for_service(stack: Stack, service: str) -> str:
    return next(p for p, svcs in stack.profile_services.items() if service in svcs)


def _guard_port_clash(cfg: Config, stack: Stack, starting: str, states: dict[str, ContainerState]) -> bool:
    """Profiles may share host ports — offer to stop the running ones first."""
    others = [p for p in stack.profiles if p != starting and running_services(stack, states, p)]
    if not others:
        return True
    console.print(f"[yellow]⚠ {cfg.port_clash_message}[/yellow]")
    console.print(f"[yellow]Running profiles: {', '.join(others)}[/yellow]")
    if confirm("Stop them now?"):
        return all(docker.run_attached(cfg, compose_for(cfg, p, "down")) == 0 for p in others)
    return confirm("Start anyway (ports may clash)?")


def _can_start_profile(ctx: AppContext, profile: str) -> bool:
    try:
        states = fetch_states(ctx.cfg, ctx.stack.profiles)
    except DockerError as exc:
        console.print(f"[red]Cannot check running profiles: {exc}[/red]")
        return False
    return _guard_port_clash(ctx.cfg, ctx.stack, profile, states)


def _offer_recreate(ctx: AppContext) -> None:
    """After a successful build, offer to recreate the running profiles so the
    fresh images (same tags) are actually picked up."""
    try:
        states = fetch_states(ctx.cfg, ctx.stack.profiles)
    except DockerError as exc:
        console.print(f"[red]Cannot list running profiles: {exc}[/red]")
        return
    running = [p for p in ctx.stack.profiles if running_services(ctx.stack, states, p)]
    if not running:
        return
    console.print("[yellow]Images rebuilt — running profiles still use the old ones.[/yellow]")
    if confirm("Recreate them now to pick up the fresh images?"):
        for p in running:
            docker.run_attached(ctx.cfg, compose_for(ctx.cfg, p, "up", "-d", "--force-recreate"))


def build_profile(ctx: AppContext, profile: str) -> None:
    """Build the profile's images (services with a `build:` section)."""
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "build"))
    if rc == 0:
        _offer_recreate(ctx)


def launch_profile(ctx: AppContext, profile: str) -> None:
    if _can_start_profile(ctx, profile):
        docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "up", "-d"))


def relaunch_profile(ctx: AppContext, profile: str) -> None:
    if _can_start_profile(ctx, profile):
        docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "down"))
        docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "up", "-d"))


def stop_profile(ctx: AppContext, profile: str) -> None:
    docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "down"))


def stop_all(ctx: AppContext) -> None:
    docker.run_attached(ctx.cfg, docker.compose_cmd(ctx.cfg, "down"))


def restart_service(ctx: AppContext) -> None:
    stack = ctx.stack
    seen: set[str] = set()
    choices: list[tuple[str, str]] = []
    for p in stack.profiles:
        for service in stack.profile_services[p]:
            if service not in seen:
                seen.add(service)
                choices.append((f"{service}  [dim]({p})[/dim]", service))
    service = choose(choices, "Restart service")
    if service is None:
        return
    profile = _profile_for_service(stack, service)
    docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "restart", service))
