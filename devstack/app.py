"""Application lifecycle: polling, rendering loop and keyboard dispatch."""

from __future__ import annotations

import time

import yaml
from rich.live import Live

from .compose import load_stack
from .config import get_config
from .console import console
from .docker import DockerError, check_prerequisites, fetch_states
from .input import pause, read_key
from .navigation import menu_entries
from .state import AppContext, AppState
from .ui.layout import render_layout, update_dashboard, update_links, update_menu


def main() -> None:
    try:
        cfg = get_config()
        stack = load_stack()
        check_prerequisites(cfg)
    except SystemExit:
        raise
    except (OSError, ValueError, yaml.YAMLError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise SystemExit(1) from None

    state = AppState()
    ctx = AppContext(cfg=cfg, stack=stack, state=state)

    def fetch_into_state() -> None:
        try:
            state.states = fetch_states(cfg, stack.profiles)
            state.docker_error = ""
        except DockerError as exc:
            state.docker_error = str(exc)

    fetch_into_state()
    next_poll = time.monotonic() + cfg.refresh_interval
    layout = render_layout(ctx)

    with Live(
        layout,
        console=console,
        screen=True,
        auto_refresh=False,
        vertical_overflow="crop",
    ) as live:
        def refresh_dashboard() -> None:
            update_dashboard(ctx, layout)
            update_links(ctx, layout)
            live.refresh()

        def refresh_menu() -> None:
            update_menu(ctx, layout)
            live.refresh()

        while True:
            try:
                timeout = max(0.0, next_poll - time.monotonic())
                choice = read_key(timeout)
            except EOFError:
                return

            if choice is None:
                fetch_into_state()
                refresh_dashboard()
                next_poll = time.monotonic() + cfg.refresh_interval
                continue

            choice = choice.lower()
            item = next(
                (m for m in menu_entries(ctx, state.menu_level) if m[0] == choice),
                None,
            )
            if item is None:
                continue

            key, _label, _hint, fn, pause_after = item
            if key == "q" and fn is None:
                return

            if pause_after:
                # Prompts and attached compose commands must not write while
                # Rich owns the live display; suspend it until they finish.
                live.stop()
                try:
                    state.notice = fn() or ""
                    pause()
                finally:
                    live.start(refresh=True)
                    fetch_into_state()
                    refresh_dashboard()
                    live.refresh()
            else:
                state.notice = fn() or ""
                refresh_menu()
                refresh_dashboard()
                live.refresh()
