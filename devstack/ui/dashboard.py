"""Dashboard rendering: profile cards built from the derived stack + live state.

Rendering is a pure function of the given state — no docker calls happen here.
"""

from __future__ import annotations

from rich.columns import Columns
from rich.markup import escape
from rich.panel import Panel

from ..compose import Stack
from ..docker import running_services
from ..state import ContainerState
from .styles import service_status


def render_profile(stack: Stack, states: dict[str, ContainerState], profile: str) -> Panel:
    """Render one compact profile card."""
    services = stack.profile_services[profile]
    running = len(running_services(stack, states, profile))
    total = len(services)
    up = running == total and total > 0
    state = "[green]● UP[/green]" if up else (
        "[yellow]◐ PARTIAL[/yellow]" if running else "[dim]○ DOWN[/dim]"
    )

    lines = [f"[bold]{escape(profile)}[/bold]  {state}  [dim]{running}/{total} running[/dim]"]
    for service in services:
        info = states.get(service)
        mark, status = service_status(info)
        meta = []
        if info and info.running_for:
            meta.append(escape(info.running_for))
        if info and info.published_ports:
            meta.append(escape(info.published_ports))
        suffix = f" [dim]· {' · '.join(meta)}[/dim]" if meta else ""
        lines.append(f"  {mark} {escape(service)} [dim]·[/dim] {status}{suffix}")

    return Panel("\n".join(lines), border_style="green" if up else "yellow" if running else "dim")


def render_dashboard(stack: Stack, states: dict[str, ContainerState]) -> Columns:
    """Render all profiles as compact cards."""
    return Columns(
        [render_profile(stack, states, profile) for profile in stack.profiles],
        equal=False,
        expand=True,
        padding=(0, 1),
    )
