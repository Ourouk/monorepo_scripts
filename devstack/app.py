"""Application lifecycle: polling, rendering loop and keyboard dispatch."""

from __future__ import annotations

import queue
import threading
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

    # State polling runs on a daemon thread so a slow or hung `docker compose
    # ps` can never freeze keyboard input: the main loop only applies whatever
    # is ready. The queue holds at most one result, so a backlog can't build.
    results: queue.Queue[dict | Exception] = queue.Queue(maxsize=1)

    def poll_forever() -> None:
        while True:
            try:
                results.put(fetch_states(cfg, stack.profiles))
            except Exception as exc:  # never let the poller die silently
                results.put(exc)
            time.sleep(cfg.refresh_interval)

    threading.Thread(target=poll_forever, name="devstack-poll", daemon=True).start()

    def apply_pending() -> bool:
        """Apply queued poll results; returns True when anything changed."""
        applied = False
        while True:
            try:
                item = results.get_nowait()
            except queue.Empty:
                break
            if isinstance(item, Exception):
                state.docker_error = str(item)
            else:
                state.states = item
                state.docker_error = ""
            applied = True
        return applied

    def fetch_sync() -> None:
        """One blocking fetch straight into the state (startup and after an
        action, where the dashboard must reflect the outcome immediately)."""
        try:
            state.states = fetch_states(cfg, stack.profiles)
            state.docker_error = ""
        except DockerError as exc:
            state.docker_error = str(exc)

    fetch_sync()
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

            if apply_pending():
                refresh_dashboard()

            if choice is None:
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
                    apply_pending()  # drop whatever the poller queued meanwhile
                    fetch_sync()
                    refresh_dashboard()
                    live.refresh()
            else:
                state.notice = fn() or ""
                refresh_menu()
                refresh_dashboard()
                live.refresh()
