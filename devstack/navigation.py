"""Menu structure and navigation state transitions.

The menu is the primary interaction model: a main list (one entry per derived
profile plus global actions) that opens per-profile (Launch/Relaunch/Stop) or
hosts sub-menus. Entries carry (key, label, hint, callback, pause_after).
"""

from __future__ import annotations

from typing import Callable, Optional

from . import actions, hosts
from .compose import is_build_profile
from .state import AppContext


def enter_profile(ctx: AppContext, profile: str) -> None:
    ctx.state.menu_level = f"profile:{profile}"


def back_to_main(ctx: AppContext) -> None:
    ctx.state.menu_level = "main"


def menu_entries(ctx: AppContext, level: str) -> list[tuple[str, str, str, Optional[Callable[[], None]], bool]]:
    if level == "main":
        entries = []
        for index, profile in enumerate(ctx.stack.profiles, 1):
            if is_build_profile(profile):
                entries.append(
                    (str(index), f"Build {profile}", "docker compose build",
                     lambda p=profile: actions.build_profile(ctx, p), True)
                )
            else:
                entries.append(
                    (str(index), f"Manage {profile}", "launch / relaunch / stop",
                     lambda p=profile: enter_profile(ctx, p), False)
                )
        entries += [
            ("r", "Restart service", "choose a service", lambda: actions.restart_service(ctx), True),
            ("x", "Stop everything", "docker compose down", lambda: actions.stop_all(ctx), True),
        ]
        if ctx.cfg.hosts:
            entries.append(
                ("h", "Manage hosts", f"{len(ctx.cfg.hosts['entries'])} entries",
                 lambda: enter_profile(ctx, "hosts"), False)
            )
        entries.append(("q", "Quit", "", None, False))
        return entries

    name = level.split(":", 1)[1]
    if name == "hosts":
        return [
            ("a", "Apply hosts entries", f"write {len(ctx.cfg.hosts['entries'])} entries",
             lambda: hosts.apply_entries(ctx.cfg, ctx.stack.name), True),
            ("d", "Remove hosts entries", "remove managed block",
             lambda: hosts.remove_entries(ctx.cfg, ctx.stack.name), True),
            ("b", "Back", "", lambda: back_to_main(ctx), False),
        ]
    return [
        ("l", f"Launch {name}", "up -d", lambda: actions.launch_profile(ctx, name), True),
        ("r", f"Relaunch {name}", "down + up -d", lambda: actions.relaunch_profile(ctx, name), True),
        ("s", f"Stop {name}", "down", lambda: actions.stop_profile(ctx, name), True),
        ("b", "Back", "", lambda: back_to_main(ctx), False),
    ]
