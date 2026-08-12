"""Top-level layout: title, dashboard, menu panel and the hint line.

`render_layout` is pure — the docker states it renders are fetched by the
application loop and passed in via `ctx.state`, not queried here.
"""

from __future__ import annotations

import os

from rich.console import Group
from rich.layout import Layout
from rich.markup import escape
from rich.panel import Panel

from ..config import ROOT
from ..hosts import hosts_injected
from ..navigation import menu_entries
from ..state import AppContext
from .dashboard import render_dashboard
from .menu import render_menu_panel


def render_title(ctx: AppContext) -> Panel:
    compose = os.path.relpath(ctx.cfg.compose_file, ROOT)
    config = os.path.relpath(ctx.cfg.config_path, ROOT)
    return Panel(
        f"[bold white]{escape(ctx.stack.name)}[/bold white]\n[dim]compose: {escape(compose)}  ·  config: {escape(config)}[/dim]",
        border_style="blue",
    )


def render_links(ctx: AppContext) -> str:
    """One line of clickable URLs for each hosts entry, but only while the
    project's block is actually injected into the hosts file."""
    if not ctx.cfg.hosts:
        return ""
    if not hosts_injected(ctx.stack.name):
        return "[dim]hosts not injected — apply via [bold]h[/bold] to get clickable URLs[/dim]"
    urls = [f"https://{escape(entry)}" for entry in ctx.cfg.hosts["entries"]]
    links = "   ".join(f"[link={u}]{u}[/link]" for u in urls)
    return f"[bold]Open:[/bold]  {links}"


def _render_body(ctx: AppContext) -> Group:
    """Dashboard plus banners for the docker-error flag and the last action's
    notice, so stale states are explained and actions give visible feedback."""
    panels = [render_dashboard(ctx.stack, ctx.state.states)]
    if ctx.state.docker_error:
        panels.insert(0, Panel(f"[red]⚠ {escape(ctx.state.docker_error)}[/red]", border_style="red"))
    if ctx.state.notice:
        panels.insert(0, Panel(ctx.state.notice, border_style="yellow"))
    return Group(*panels)


def render_layout(ctx: AppContext) -> Layout:
    """Compose the full screen, pinning header/menu/footer so the Actions menu
    is always visible even when the dashboard would overflow the terminal."""
    level = ctx.state.menu_level
    menu = render_menu_panel(ctx, level)

    layout = Layout()
    layout.split_column(
        Layout(render_title(ctx), name="header", size=3),
        Layout(_render_body(ctx), name="body", ratio=1, minimum_size=1),
        Layout(render_links(ctx), name="links", size=1),
        Layout(menu, name="menu", size=len(menu_entries(ctx, level)) + 2),
        Layout(
            "[dim]Keys are case-insensitive · Ctrl+C exits · status refreshes automatically[/dim]",
            name="footer",
            size=1,
        ),
    )
    return layout


def update_dashboard(ctx: AppContext, layout: Layout) -> None:
    layout["body"].update(_render_body(ctx))


def update_links(ctx: AppContext, layout: Layout) -> None:
    layout["links"].update(render_links(ctx))


def update_menu(ctx: AppContext, layout: Layout) -> None:
    level = ctx.state.menu_level
    layout["menu"].update(render_menu_panel(ctx, level))
    layout["menu"].size = len(menu_entries(ctx, level)) + 2
