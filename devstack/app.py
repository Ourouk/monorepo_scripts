"""Application lifecycle: polling, rendering loop and keyboard dispatch."""

from __future__ import annotations

import time

from rich.live import Live

from .compose import load_stack
from .config import get_config
from .console import console
from .docker import check_prerequisites, fetch_states
from .input import pause, read_key
from .navigation import menu_entries
from .state import AppContext, AppState
from .ui.layout import render_layout


def main() -> None:
    cfg = get_config()
    stack = load_stack()
    check_prerequisites(cfg)

    state = AppState()
    ctx = AppContext(cfg=cfg, stack=stack, state=state)
    refresh_per_second = 1.0 / cfg.refresh_interval
    state.states = fetch_states(cfg, stack.profiles)
    next_poll = time.monotonic() + cfg.refresh_interval

    with Live(
        render_layout(ctx),
        console=console,
        auto_refresh=True,
        refresh_per_second=refresh_per_second,
        vertical_overflow="crop",
    ) as live:
        def refresh_view(*, refresh: bool = False) -> None:
            state.states = fetch_states(cfg, stack.profiles)
            live.update(render_layout(ctx), refresh=refresh)

        while True:
            try:
                timeout = max(0.0, next_poll - time.monotonic())
                choice = read_key(timeout)
            except EOFError:
                return

            if choice is None:
                refresh_view()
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
                    fn()
                    pause()
                finally:
                    live.start(refresh=True)
                    refresh_view(refresh=True)
            else:
                fn()
                refresh_view(refresh=True)
