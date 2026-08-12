"""Managed /etc/hosts block via the sibling hostctl/hostsctl.py helper.

Apply/Remove are elevated with the native per-OS auth UI (pkexec/sudo on Linux,
osascript on macOS, a hidden elevated powershell on Windows). The block is
scoped to the compose project name (stack.name) so concurrent projects own
distinct blocks in the hosts file.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import sys

from .config import ROOT, Config

HOSTSCTL_PATH = os.path.join(ROOT, "hostctl", "hostsctl.py")


def hosts_file_path() -> str:
    if platform.system() == "Windows":
        return r"C:\Windows\System32\drivers\etc\hosts"
    return "/etc/hosts"


def hosts_injected(project: str, path: str | None = None) -> bool:
    """True when the project's managed block is present in the hosts file."""
    if path is None:
        path = hosts_file_path()
    tag = f" [{project}]" if project else ""
    start = f"# --- hostsctl start{tag} ---"
    end = f"# --- hostsctl end{tag} ---"
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            content = fh.read()
    except OSError:
        return False
    return bool(
        re.search(rf"^{re.escape(start)}$", content, re.MULTILINE)
        and re.search(rf"^{re.escape(end)}$", content, re.MULTILINE)
    )


def _hosts_argv(cfg: Config, action: str, project: str) -> list[str]:
    argv = [sys.executable, HOSTSCTL_PATH, action,
            "--project", project,
            "--target-ip", cfg.hosts["target_ip"]]
    for entry in cfg.hosts["entries"]:
        argv += ["--entry", entry]
    return argv


def _spawn_hostsctl(cfg: Config, action: str, project: str) -> int:
    if _is_admin():
        return subprocess.call(_hosts_argv(cfg, action, project))
    return subprocess.call(_elevated_hostsctl_argv(cfg, action, project))


def _elevated_hostsctl_argv(cfg: Config, action: str, project: str) -> list[str]:
    if sys.platform == "darwin":
        shell_cmd = " ".join(_quote(a) for a in _hosts_argv(cfg, action, project))
        apple = shell_cmd.replace("\\", "\\\\").replace('"', '\\"')
        return ["osascript", "-e", f'do shell script "{apple}" with administrator privileges']
    if os.name == "nt":
        argv = _hosts_argv(cfg, action, project)
        return ["powershell", "-NoProfile", "-Command",
                "Start-Process "
                f"-FilePath {_ps_string(argv[0])} "
                f"-ArgumentList {_ps_array(argv[1:])} "
                "-Verb RunAs -Wait -WindowStyle Hidden"]
    if shutil.which("pkexec"):
        return ["pkexec", *_hosts_argv(cfg, action, project)]
    return ["sudo", *_hosts_argv(cfg, action, project)]


def apply_entries(cfg: Config, project: str) -> str | None:
    rc = _spawn_hostsctl(cfg, "apply", project)
    if rc != 0:
        return f"[red]hosts apply failed (exit {rc}).[/red]"
    return "[green]hosts entries applied.[/green]"


def remove_entries(cfg: Config, project: str) -> str | None:
    rc = _spawn_hostsctl(cfg, "remove", project)
    if rc != 0:
        return f"[red]hosts remove failed (exit {rc}).[/red]"
    return "[green]hosts entries removed.[/green]"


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


def _ps_string(arg: str) -> str:
    """PowerShell single-quoted string literal (quotes are doubled inside)."""
    return "'" + arg.replace("'", "''") + "'"


def _ps_array(items: list[str]) -> str:
    """PowerShell array literal: Start-Process re-quotes each element for the
    child's command line, so paths containing spaces survive elevation."""
    return "@(" + ", ".join(_ps_string(i) for i in items) + ")"
