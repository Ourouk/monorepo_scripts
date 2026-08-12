"""docker compose plumbing: command construction, prerequisites, state polling."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

from .config import ROOT, Config
from .console import console
from .state import ContainerState


class DockerError(Exception):
    """Docker is not reachable or returned unusable output."""


def compose_cmd(cfg: Config, *args: str) -> list[str]:
    cmd = ["docker", "compose", "-f", cfg.compose_file]
    if cfg.env_file:
        cmd += ["--env-file", cfg.env_file]
    return [*cmd, *args]


def compose_for(cfg: Config, profile: str, *args: str) -> list[str]:
    return compose_cmd(cfg, "--profile", profile, *args)


def run_attached(cfg: Config, cmd: list[str]) -> int:
    """Run a compose command with the terminal attached (streams output)."""
    console.print("$ " + " ".join(cmd), style="dim")
    print()
    try:
        return subprocess.call(cmd, cwd=ROOT)
    except KeyboardInterrupt:  # Ctrl+C during an attached command — back to menu
        print()
        return 130


def check_prerequisites(cfg: Config) -> None:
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


def fetch_states(cfg: Config, profiles: list[str]) -> dict[str, ContainerState]:
    """service name -> ContainerState for every profile container.

    Raises DockerError when the daemon is unreachable or the compose output is
    unusable, so callers can surface it instead of rendering "not created"."""
    out = subprocess.run(
        [*compose_cmd(cfg), *[f"--profile={p}" for p in profiles], "ps", "-a", "--format", "json"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    )
    if out.returncode != 0:
        raise DockerError(
            f"docker compose ps failed (exit {out.returncode})"
            + (f": {out.stderr.strip()}" if out.stderr.strip() else "")
        )
    states: dict[str, ContainerState] = {}
    text = out.stdout
    if text.lstrip().startswith("["):
        # Some compose versions emit a single JSON array instead of JSON lines.
        try:
            records = json.loads(text)
        except json.JSONDecodeError:
            raise DockerError("unexpected docker compose ps output: not JSON") from None
        for c in records:
            if isinstance(c, dict):
                _record(states, c)
        return states
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            c = json.loads(line)
        except json.JSONDecodeError:
            continue
        _record(states, c)
    return states


def _record(states: dict[str, ContainerState], c: dict) -> None:
    service = c.get("Service", "")
    if not service:
        return
    states[service] = ContainerState(
        state=c.get("State", ""),
        status=c.get("Status", ""),
        exit_code=c.get("ExitCode", 0),
        health=c.get("Health", ""),
        running_for=c.get("RunningFor", ""),
        published_ports=_ports_text(c),
    )


def _ports_text(c: dict) -> str:
    """Compact rendering of the published ports, tolerant of compose version
    drift (string PublishedPorts vs. a Ports list in older output)."""
    published = c.get("PublishedPorts")
    if isinstance(published, str):
        return published
    ports = c.get("Ports")
    if isinstance(ports, list):
        rendered = []
        for p in ports:
            if not isinstance(p, dict):
                continue
            host = p.get("IP") or ""
            rendered.append(
                f"{host + ':' if host else ''}{p.get('PublicPort')}->{p.get('PrivatePort')}/{p.get('Type')}"
            )
        return ", ".join(rendered)
    return ""


def running_services(stack, states: dict[str, ContainerState], profile: str) -> list[str]:
    return [s for s in stack.profile_services[profile]
            if states.get(s, ContainerState()).state == "running"]
