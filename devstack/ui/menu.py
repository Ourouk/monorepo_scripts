"""Menu panel rendering for the current navigation level."""

from __future__ import annotations

from rich.markup import escape
from rich.panel import Panel

from ..navigation import menu_entries
from ..state import AppContext


def render_menu_panel(ctx: AppContext, level: str) -> Panel:
    menu = menu_entries(ctx, level)
    title = "Actions" if level == "main" else level.split(":", 1)[1].title()
    rows = []
    for key, label, hint, _fn, _pause in menu:
        if key == "q":
            style = "red"
        elif key == "x":
            style = "yellow"
        else:
            style = "cyan"
        line = f"[{style}] {key.upper()} [/]{label}"
        if hint:
            line += f"  [dim]{escape(hint)}[/dim]"
        rows.append(line)
    return Panel("\n".join(rows), title=title, border_style="cyan", expand=False)
