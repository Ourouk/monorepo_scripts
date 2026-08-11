#!/usr/bin/env python3
"""
devstack.py — interactive TUI helper for a docker compose development stack.

Everything is derived from the compose file named in stack.yaml (compose_file):
profiles and their services come straight from each service's `profiles:` key
(a service may belong to several profiles; services without a profiles key run
under any profile). The tool launches, relaunches (down/up) and stops each
derived profile, follows logs and restarts individual services — no profile or
service lists are hardcoded here.

Dependencies: rich and PyYAML. Runs the same on Linux, macOS and Git-Bash/Windows:

  pip install rich pyyaml && python3 devstack.py   # or: python devstack.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

import yaml
from rich.console import Console, Group
from rich.columns import Columns
from rich.live import Live
from rich.markup import escape
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(ROOT, os.environ.get("STACK_CONFIG", "stack.yaml"))

console = Console()


# ---------------------------------------------------------------------------
# Config + compose loading (requires PyYAML)
# ---------------------------------------------------------------------------

def load_config() -> dict:
    with open(CONFIG_FILE, encoding="utf-8") as f:
        return yaml.safe_load(f)


CFG = load_config()
COMPOSE_FILE = os.path.join(ROOT, CFG["compose_file"])
ENV_FILE = os.path.join(ROOT, CFG["env_file"]) if CFG.get("env_file") else None

with open(COMPOSE_FILE, encoding="utf-8") as f:
    COMPOSE_DATA: dict = yaml.safe_load(f)

PORT_CLASH_MSG = CFG["port_clash"]["message"]
REFRESH_INTERVAL = float(CFG.get("refresh_interval", 5))
HOSTS_CFG = CFG.get("hosts")  # optional: {target_ip, entries}


def derive_profiles(compose: dict) -> tuple[list[str], dict[str, list[str]]]:
    """Return (ordered profile names, profile -> services) from the compose file."""
    services = compose.get("services", {})
    profile_services: dict[str, list[str]] = {}
    unprofiled: list[str] = []
    for svc, cfg in services.items():
        profs = cfg.get("profiles") or []
        if profs:
            for prof in profs:
                profile_services.setdefault(prof, []).append(svc)
        else:
            unprofiled.append(svc)
    if profile_services:
        for prof in profile_services:
            profile_services[prof].extend(unprofiled)
    else:
        profile_services["default"] = unprofiled or list(services)
    return list(profile_services), profile_services


# Profile names in first-appearance order + their derived service lists.
PROFILES, PROFILE_SERVICES = derive_profiles(COMPOSE_DATA)
STACK_NAME = (
    COMPOSE_DATA.get("name")
    or os.path.splitext(os.path.basename(COMPOSE_FILE))[0]
).upper()


# ---------------------------------------------------------------------------
# Terminal cosmetics (via rich)
# ---------------------------------------------------------------------------

def ask(prompt: str = "") -> str:
    """input() that exits cleanly when stdin is closed (piped runs)."""
    try:
        return Prompt.ask(prompt, console=console).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def pause() -> None:
    Prompt.ask("\nPress Enter to continue…", console=console)


# ---------------------------------------------------------------------------
# docker compose plumbing
# ---------------------------------------------------------------------------

def compose_cmd(*args: str) -> list[str]:
    cmd = ["docker", "compose", "-f", COMPOSE_FILE]
    if ENV_FILE:
        cmd += ["--env-file", ENV_FILE]
    return [*cmd, *args]


def compose_for(profile: str, *args: str) -> list[str]:
    return compose_cmd("--profile", profile, *args)


def run_attached(cmd: list[str]) -> int:
    """Run a compose command with the terminal attached (streams output)."""
    console.print("$ " + " ".join(cmd), style="dim")
    print()
    try:
        return subprocess.call(cmd, cwd=ROOT)
    except KeyboardInterrupt:  # Ctrl+C during logs/attached up — back to menu
        print()
        return 130


def check_prerequisites() -> None:
    if not shutil.which("docker"):
        console.print("[red]docker not found on PATH — install Docker Desktop / Engine first.[/red]")
        sys.exit(1)
    if subprocess.call(
        ["docker", "compose", "version"], cwd=ROOT,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) != 0:
        console.print("[red]'docker compose' (v2 plugin) is not available.[/red]")
        sys.exit(1)
    if subprocess.call(
        ["docker", "info"], cwd=ROOT,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ) != 0:
        console.print("[red]Docker daemon is not running — start Docker first.[/red]")
        sys.exit(1)


def fetch_states() -> dict[str, dict]:
    """service name -> {state, status, exit_code, health} for every profile container."""
    out = subprocess.run(
        [*compose_cmd(), *[f"--profile={p}" for p in PROFILES], "ps", "-a", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True,
    )
    states: dict[str, dict] = {}
    for line in out.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except json.JSONDecodeError:
            continue
        states[c.get("Service", "")] = {
            "state": c.get("State", ""),
            "status": c.get("Status", ""),
            "exit_code": c.get("ExitCode", 0),
            "health": c.get("Health", ""),
        }
    return states


def running_services(states: dict[str, dict], profile: str) -> list[str]:
    return [s for s in PROFILE_SERVICES[profile]
            if states.get(s, {}).get("state") == "running"]


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def render_dashboard(states: dict[str, dict]) -> Columns:
    columns = []
    for profile in PROFILES:
        running = running_services(states, profile)
        badge = "[green]● up[/green]" if running else "[dim]○ down[/dim]"
        lines = [f"[bold]{profile.upper():6}[/bold] {badge}"]
        for svc in PROFILE_SERVICES[profile]:
            info = states.get(svc)
            if info is None:
                mark, txt = "[dim]–[/dim]", "[dim]not created[/dim]"
            elif info["state"] == "running":
                health = {"healthy": "[green]healthy[/green]", "unhealthy": "[red]UNHEALTHY[/red]"}.get(
                    info["health"],
                    "[yellow]starting…[/yellow]" if info["health"] == "" else f"[yellow]{info['health']}[/yellow]")
                mark, txt = "[green]●[/green]", health
            else:
                mark, txt = "[red]✗[/red]", f"[red]{info['status'] or 'exited'}[/red]"
            lines.append(f"    {mark} {svc:26} {txt}")
        columns.append(Group(*lines))
    return Columns(columns, equal=True, expand=True, padding=(0, 2))


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------

def confirm(prompt: str) -> bool:
    return Confirm.ask(prompt, default=False, console=console)


def guard_port_clash(starting: str, states: dict[str, dict]) -> bool:
    """Profiles may share host ports — offer to stop the running ones first."""
    others = [p for p in PROFILES if p != starting and running_services(states, p)]
    if not others:
        return True
    console.print(f"[yellow]⚠ {PORT_CLASH_MSG}[/yellow]")
    console.print(f"[yellow]  Currently running: {', '.join(others)}[/yellow]")
    if confirm("Stop them now?"):
        ok = True
        for p in others:
            ok = run_attached(compose_for(p, "down")) == 0 and ok
        return ok
    return confirm("Start anyway (ports may clash)?")


def action_launch(profile: str) -> None:
    if not guard_port_clash(profile, fetch_states()):
        return
    run_attached(compose_for(profile, "up", "-d"))


def action_relaunch(profile: str) -> None:
    if not guard_port_clash(profile, fetch_states()):
        return
    run_attached(compose_for(profile, "down"))
    run_attached(compose_for(profile, "up", "-d"))


def action_stop(profile: str) -> None:
    run_attached(compose_for(profile, "down"))


def action_stop_all() -> None:
    run_attached(compose_cmd("down"))


def action_logs(states: dict[str, dict]) -> None:
    choices: list[tuple[str, str | None]] = [(f"all {p} services", p) for p in PROFILES]
    choices += [(f"{s}  [dim]({p})[/dim]", s) for p in PROFILES for s in PROFILE_SERVICES[p]]
    print()
    for i, (label, _) in enumerate(choices, 1):
        console.print(f"  [[{i:2}] {label}]")
    raw = ask("\nFollow logs for (number, empty = cancel): ")
    if not raw:
        return
    try:
        target = choices[int(raw) - 1][1]
    except (ValueError, IndexError):
        console.print("[red]Invalid choice.[/red]")
        return
    profile = target if target in PROFILES else next(
        p for p, svcs in PROFILE_SERVICES.items() if target in svcs)
    svc = [] if target in PROFILES else [target]
    console.print("Streaming logs — Ctrl+C to return to the menu.", style="dim")
    run_attached(compose_for(profile, "logs", "-f", "--tail=200", *svc))


def action_restart(states: dict[str, dict]) -> None:
    seen: set[str] = set()
    choices: list[tuple[str, str]] = []
    for p in PROFILES:
        for s in PROFILE_SERVICES[p]:
            if s in seen:
                continue
            seen.add(s)
            choices.append((f"{s}  [dim]({p})[/dim]", s))
    print()
    for i, (label, _) in enumerate(choices, 1):
        console.print(f"  [[{i:2}] {label}]")
    raw = ask("\nRestart service (number, empty = cancel): ")
    if not raw:
        return
    try:
        svc = choices[int(raw) - 1][1]
    except (ValueError, IndexError):
        console.print("[red]Invalid choice.[/red]")
        return
    profile = next(p for p, svcs in PROFILE_SERVICES.items() if svc in svcs)
    run_attached(compose_for(profile, "restart", svc))


# ---------------------------------------------------------------------------
# Hosts (managed /etc/hosts block via hostsctl.py)
# ---------------------------------------------------------------------------

HOSTSCTL_PATH = os.path.join(ROOT, "hostctl", "hostsctl.py")
HOSTS_TARGET = "/etc/hosts"  # informational; hostsctl.py picks the real path


def _hosts_argv(action: str) -> list[str]:
    """Build the hostsctl.py argv with --target-ip / --entry from HOSTS_CFG."""
    argv = [sys.executable, HOSTSCTL_PATH, action,
            "--target-ip", HOSTS_CFG["target_ip"]]
    for entry in HOSTS_CFG["entries"]:
        argv += ["--entry", entry]
    return argv


def _spawn_hostsctl(action: str) -> int:
    """Run hostsctl.py for the given action (status uses no elevation)."""
    if action == "status":
        return subprocess.call(_hosts_argv("status"))
    if is_admin():
        return subprocess.call(_hosts_argv(action))
    return subprocess.call(_elevated_hostsctl_argv(action))


def _elevated_hostsctl_argv(action: str) -> list[str]:
    """Wrap hostsctl.py argv in an OS-native elevation launcher."""
    if sys.platform == "darwin":
        # macOS native popup: "with administrator privileges".
        # Build a shell command (single-quote escaped) and embed it in an
        # AppleScript string, escaping backslashes and double quotes.
        shell_cmd = " ".join(_quote(a) for a in _hosts_argv(action))
        apple = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
        return ["osascript", "-e",
                f'do shell script "{apple}" with administrator privileges']
    if os.name == "nt":
        # Windows UAC popup; elevated child runs hidden. -Wait blocks.
        inner = " ".join(_quote(a) for a in _hosts_argv(action))
        return ["powershell", "-NoProfile", "-Command",
                f"Start-Process python -ArgumentList '{inner}' "
                f"-Verb RunAs -Wait -WindowStyle Hidden"]
    # POSIX: prefer pkexec (graphical popup), fall back to sudo (terminal prompt).
    if shutil.which("pkexec"):
        return ["pkexec", *_hosts_argv(action)]
    return ["sudo", *_hosts_argv(action)]


def action_hosts_apply() -> None:
    rc = _spawn_hostsctl("apply")
    if rc != 0:
        console.print(f"[red]hosts apply failed (exit {rc}).[/red]")


def action_hosts_remove() -> None:
    rc = _spawn_hostsctl("remove")
    if rc != 0:
        console.print(f"[red]hosts remove failed (exit {rc}).[/red]")


def action_hosts_status() -> None:
    _spawn_hostsctl("status")


def is_admin() -> bool:
    if os.name == "nt":
        import ctypes

        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return os.geteuid() == 0


def _quote(arg: str) -> str:
    """Quote an argv element for embedding in a shell string (single-quote safe).

    Uses POSIX shell single-quote escaping: a single quote inside the
    quoted string is represented as '\\'' (close, escaped quote, open).
    """
    return "'" + arg.replace("'", "'\\''") + "'"


# ---------------------------------------------------------------------------
# Main loop
# ---------------------------------------------------------------------------

CURRENT_MENU: dict[str, object] = {"level": "main"}


def menu_entries(level: str) -> list[tuple[str, str, str, object, bool]]:
    """(key, label, hint, callable, pause_after) for a menu level."""
    if level == "main":
        entries: list[tuple[str, str, object, bool]] = []
        for profile in PROFILES:
            def enter(p=profile):
                enter_profile(p)
            enter._inside_live = True  # noqa: SLF001
            entries.append((f"{profile} profile", f"--profile {profile} …", enter, False))
        entries.append(("Stop everything", "docker compose down",
                        action_stop_all, True))
        entries.append(("Restart a service", "docker compose restart <service>",
                        lambda: action_restart(fetch_states()), True))
        entries.append(("Logs…", "follow a profile/service (Ctrl+C to stop)",
                        lambda: action_logs(fetch_states()), True))
        if HOSTS_CFG:
            def enter_hosts():
                enter_profile("hosts")
            enter_hosts._inside_live = True  # noqa: SLF001
            entries.append(("hosts", f"manage {len(HOSTS_CFG['entries'])} /etc/hosts entries",
                            enter_hosts, False))
        entries.append(("Quit", "", None, False))
    else:  # sub-menu
        name = level.split(":", 1)[1]
        if name == "hosts":
            entries = [
                ("Apply", f"write {len(HOSTS_CFG['entries'])} entries"
                          f" to {HOSTS_TARGET}", action_hosts_apply, True),
                ("Remove", "strip the managed block from /etc/hosts",
                           action_hosts_remove, True),
                ("Status", "check which entries are present",
                            action_hosts_status, True),
            ]
        else:
            entries = [
                (f"Launch {name}", f"--profile {name} up -d",
                 lambda p=name: action_launch(p), True),
                (f"Relaunch {name}", f"--profile {name} down && up -d",
                 lambda p=name: action_relaunch(p), True),
                (f"Stop {name}", f"--profile {name} down",
                 lambda p=name: action_stop(p), True),
            ]
        back_to_main._inside_live = True  # noqa: SLF001

    menu: list[tuple[str, str, str, object, bool]] = []
    for i, (label, hint, fn, pause_after) in enumerate(entries, 1):
        key = "q" if fn is None and label == "Quit" else str(i)
        menu.append((key, label, hint, fn, pause_after))
    if level != "main":
        menu.append(("q", "Back to main menu", "", back_to_main, False))
    return menu


def enter_profile(profile: str) -> None:
    CURRENT_MENU["level"] = f"profile:{profile}"


def back_to_main() -> None:
    CURRENT_MENU["level"] = "main"


def render_menu(menu) -> Group:
    lines = []
    for key, label, hint, _fn, _pause in menu:
        line = f"[cyan]{escape(f'[{key}]')}[/cyan] {label}"
        if hint:
            line += f"  [dim]{escape(hint)}[/dim]"
        lines.append(f"  {line}")
    return Group(*lines)


def render_menu_panel(level: str) -> Panel:
    """Menu Panel for the given level (rendered above the live dashboard)."""
    menu = menu_entries(level)
    title = "Menu" if level == "main" else f"Menu — {level.split(':', 1)[1]}"
    return Panel(render_menu(menu), title=title, expand=False)


def render_title() -> Group:
    """Static title line, rendered at the very top (above the menu)."""
    return Group(f"[bold]{STACK_NAME}[/bold]  [dim]({COMPOSE_FILE})[/dim]",
                 "[dim]──────────[/dim]" * 7)


def main() -> None:
    check_prerequisites()
    refresh_per_second = 1.0 / REFRESH_INTERVAL
    while True:
        with Live(console=console, auto_refresh=True,
                  refresh_per_second=refresh_per_second,
                  get_renderable=lambda: render_dashboard(fetch_states())) as live:
            live.console.print(render_title())
            live.console.print(render_menu_panel(CURRENT_MENU["level"]))
            while True:
                level = CURRENT_MENU["level"]
                choice = ask("\n> ").lower()
                item = next((m for m in menu_entries(level)
                            if m[0] == choice), None)
                if item is None:
                    live.console.print("[red]Unknown choice.[/red]")
                    pause()
                    continue
                key, _label, _hint, fn, pause_after = item
                if key == "q" and fn is None:
                    return
                if getattr(fn, "_inside_live", False):
                    fn()
                    if CURRENT_MENU["level"] != level:
                        live.console.print(render_menu_panel(CURRENT_MENU["level"]))
                    continue
                break
        fn()
        if pause_after:
            pause()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBye.")
