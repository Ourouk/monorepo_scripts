"""Managed /etc/hosts block via the sibling hostctl/hostsctl.py helper.

Apply/Remove are elevated with the native per-OS auth UI (pkexec/sudo on Linux,
osascript on macOS, a hidden elevated powershell on Windows). Status is always
non-elevated. The block is scoped to the compose project name (stack.name) so
concurrent projects own distinct blocks in the hosts file.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

from .config import ROOT, Config
from .console import console

HOSTSCTL_PATH = os.path.join(ROOT, "hostctl", "hostsctl.py")


def _hosts_argv(cfg: Config, action: str, project: str) -> list[str]:
    argv = [sys.executable, HOSTSCTL_PATH, action,
            "--project", project,
            "--target-ip", cfg.hosts["target_ip"]]
    for entry in cfg.hosts["entries"]:
        argv += ["--entry", entry]
    return argv


def _spawn_hostsctl(cfg: Config, action: str, project: str) -> int:
    if action == "status":
        return subprocess.call(_hosts_argv(cfg, "status", project))
    if _is_admin():
        return subprocess.call(_hosts_argv(cfg, action, project))
    return subprocess.call(_elevated_hostsctl_argv(cfg, action, project))


def _elevated_hostsctl_argv(cfg: Config, action: str, project: str) -> list[str]:
    if sys.platform == "darwin":
        shell_cmd = " ".join(_quote(a) for a in _hosts_argv(cfg, action, project))
        apple = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
        return ["osascript", "-e", f'do shell script "{apple}" with administrator privileges']
    if os.name == "nt":
        inner = " ".join(_quote(a) for a in _hosts_argv(cfg, action, project))
        return ["powershell", "-NoProfile", "-Command",
                f"Start-Process python -ArgumentList '{inner}' -Verb RunAs -Wait -WindowStyle Hidden"]
    if shutil.which("pkexec"):
        return ["pkexec", *_hosts_argv(cfg, action, project)]
    return ["sudo", *_hosts_argv(cfg, action, project)]


def apply_entries(cfg: Config, project: str) -> None:
    rc = _spawn_hostsctl(cfg, "apply", project)
    if rc != 0:
        console.print(f"[red]hosts apply failed (exit {rc}).[/red]")


def remove_entries(cfg: Config, project: str) -> None:
    rc = _spawn_hostsctl(cfg, "remove", project)
    if rc != 0:
        console.print(f"[red]hosts remove failed (exit {rc}).[/red]")


def show_status(cfg: Config, project: str) -> None:
    _spawn_hostsctl(cfg, "status", project)


def _is_admin() -> bool:
    if os.name == "nt":
        import ctypes
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return os.geteuid() == 0


def _quote(arg: str) -> str:
    return "'" + arg.replace("'", "'\\''") + "'"
