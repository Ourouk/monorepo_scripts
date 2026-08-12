"""Compose actions: launch / relaunch / stop / build profiles and restart services."""

from __future__ import annotations

from . import docker
from .compose import Stack
from .config import Config
from .console import console
from .docker import DockerError, compose_for, fetch_states, running_services
from .input import choose, confirm
from .state import AppContext, ContainerState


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


def _recreate_running(ctx: AppContext, running: list[str]) -> None:
    for p in running:
        docker.run_attached(ctx.cfg, compose_for(ctx.cfg, p, "up", "-d", "--force-recreate"))


def _offer_recreate(ctx: AppContext) -> None:
    """After a successful build, recreate running profiles so the fresh images
    (same tags) are actually picked up — automatically when configured,
    otherwise after a confirmation prompt."""
    try:
        states = fetch_states(ctx.cfg, ctx.stack.profiles)
    except DockerError as exc:
        console.print(f"[red]Cannot list running profiles: {exc}[/red]")
        return
    running = [p for p in ctx.stack.profiles if running_services(ctx.stack, states, p)]
    if not running:
        return
    console.print("[yellow]Images rebuilt — running profiles still use the old ones.[/yellow]")
    if ctx.cfg.recreate_after_build or confirm("Recreate them now to pick up the fresh images?"):
        _recreate_running(ctx, running)


def build_profile(ctx: AppContext, profile: str) -> str | None:
    """Build the profile's images (services with a `build:` section)."""
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "build"))
    if rc != 0:
        return f"[red]{profile} build failed (exit {rc}).[/red]"
    _offer_recreate(ctx)
    return f"[green]{profile} built.[/green]"


def launch_profile(ctx: AppContext, profile: str) -> str | None:
    if not _can_start_profile(ctx, profile):
        return "[red]Profile not started.[/red]"
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "up", "-d"))
    if rc != 0:
        return f"[red]{profile} launch failed (exit {rc}).[/red]"
    return f"[green]{profile} launched.[/green]"


def relaunch_profile(ctx: AppContext, profile: str) -> str | None:
    if not _can_start_profile(ctx, profile):
        return "[red]Profile not relaunched.[/red]"
    down = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "down"))
    if down != 0:
        return f"[red]{profile} relaunch failed at down (exit {down}).[/red]"
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "up", "-d"))
    if rc != 0:
        return f"[red]{profile} relaunch failed (exit {rc}).[/red]"
    return f"[green]{profile} relaunched.[/green]"


def stop_profile(ctx: AppContext, profile: str) -> str | None:
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "down"))
    if rc != 0:
        return f"[red]{profile} stop failed (exit {rc}).[/red]"
    return f"[green]{profile} stopped.[/green]"


def stop_all(ctx: AppContext) -> str | None:
    rc = docker.run_attached(ctx.cfg, docker.compose_cmd(ctx.cfg, "down"))
    if rc != 0:
        return f"[red]Stop everything failed (exit {rc}).[/red]"
    return "[green]All profiles stopped.[/green]"


def open_urls(ctx: AppContext) -> str | None:
    """Open each configured hosts entry in the default browser."""
    import webbrowser

    for entry in ctx.cfg.hosts["entries"]:
        url = f"https://{entry}"
        console.print(f"[dim]Opening {url}[/dim]")
        webbrowser.open(url)
    return f"[green]Opened {len(ctx.cfg.hosts['entries'])} URL(s) in the browser.[/green]"


def restart_service(ctx: AppContext) -> str | None:
    """Restart one service, disambiguating the profile when a service belongs
    to several (each (service, profile) pair is offered separately)."""
    stack = ctx.stack
    choices: list[tuple[str, str]] = []
    for p in stack.profiles:
        for service in stack.profile_services[p]:
            profiles = [p2 for p2, svcs in stack.profile_services.items() if service in svcs]
            label = service if len(profiles) == 1 else f"{service}  [dim]({p})[/dim]"
            choices.append((label, f"{p}\x00{service}"))
    choice = choose(choices, "Restart service")
    if choice is None:
        return None
    profile, service = choice.split("\x00", 1)
    rc = docker.run_attached(ctx.cfg, compose_for(ctx.cfg, profile, "restart", service))
    if rc != 0:
        return f"[red]Restart {service} failed (exit {rc}).[/red]"
    return f"[green]Restarted {service}.[/green]"
