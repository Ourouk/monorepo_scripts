"""Central status styles and the compact service status marker/label builder."""

from __future__ import annotations

from rich.markup import escape

from ..state import ContainerState

STATUS_STYLE = {
    "running": "green",
    "healthy": "green",
    "unhealthy": "red",
    "starting": "yellow",
    "stopped": "dim",
    "error": "red",
}


def service_status(info: ContainerState | None) -> tuple[str, str]:
    """Return a compact Rich marker and status label for one service."""
    if info is None:
        return "[dim]○[/dim]", "[dim]not created[/dim]"
    if info.state == "running":
        health = info.health
        if health == "healthy":
            return "[green]●[/green]", "[green]healthy[/green]"
        if health == "unhealthy":
            return "[red]●[/red]", "[red]unhealthy[/red]"
        if health:
            return "[yellow]●[/yellow]", f"[yellow]{escape(health)}[/yellow]"
        return "[green]●[/green]", "[green]running[/green]"
    return "[red]●[/red]", f"[red]{escape(info.status or 'exited')}[/red]"
