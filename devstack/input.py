"""Terminal input helpers (cross-platform key reading, prompts, pickers)."""

from __future__ import annotations

import os
import select
import sys
import time

from rich.prompt import Confirm, Prompt

from .console import console


def read_key(timeout: float | None = None) -> str | None:
    """Read a single keypress without requiring Enter (cross-platform)."""
    if not sys.stdin.isatty():
        ch = sys.stdin.read(1)
        if ch == "":
            raise EOFError
        return ch
    if os.name == "nt":
        import msvcrt

        if timeout is not None:
            deadline = time.monotonic() + timeout
            while not msvcrt.kbhit():
                if time.monotonic() >= deadline:
                    return None
                time.sleep(0.01)
        ch = msvcrt.getwch()
    else:
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            if timeout is not None and not select.select([fd], [], [], timeout)[0]:
                return None
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    if ch in ("\x03", "\x1a"):  # Ctrl+C / Ctrl+Z
        raise KeyboardInterrupt
    return ch


def ask(prompt: str = "") -> str:
    """input() that exits cleanly when stdin is closed (piped runs)."""
    try:
        return Prompt.ask(prompt, console=console).strip()
    except EOFError:
        print()
        raise SystemExit(0) from None


def pause() -> None:
    Prompt.ask("\nPress Enter to continue…", console=console)


def confirm(prompt: str) -> bool:
    return Confirm.ask(prompt, default=False, console=console)


def choose(items: list[tuple[str, str]], prompt: str) -> str | None:
    """Small numbered picker used only when a target cannot be inferred."""
    if not items:
        console.print("[yellow]Nothing available.[/yellow]")
        pause()
        return None

    console.print()
    for i, (label, _) in enumerate(items, 1):
        console.print(f"  [cyan]{i:>2}[/cyan]  {label}")
    raw = ask(f"\n{prompt} [dim](Enter to cancel)[/dim]")
    if not raw:
        return None
    try:
        return items[int(raw) - 1][1]
    except (ValueError, IndexError):
        console.print("[red]Invalid choice.[/red]")
        pause()
        return None
