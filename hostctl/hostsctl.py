#!/usr/bin/env python3
"""hostsctl.py - manage a small managed block in the system hosts file.

Stateless: reads hostctl.json from the current working directory and
rewrites the managed block in the hosts file. No backups, no state.

Configuration can also be supplied inline via --target-ip / --entry,
which lets other tools (e.g. devstack.py) drive hostsctl without creating
a temporary hostctl.json.
"""

import argparse
import ipaddress
import json
import os
import platform
import re
import sys

CONFIG_FILE = "hostctl.json"
START_MARKER = "# --- hostsctl start ---"
END_MARKER = "# --- hostsctl end ---"


def _markers(project):
    """Marker pair for a block. Scoped to a project when one is given."""
    tag = f" [{project}]" if project else ""
    return f"# --- hostsctl start{tag} ---", f"# --- hostsctl end{tag} ---"


def validate_project(value):
    if not isinstance(value, str) or not value.strip():
        sys.exit("error: 'project' must be a non-empty string")
    project = value.strip()
    if any(ch in project for ch in "\n[]"):
        sys.exit(f"error: 'project' must not contain newlines or brackets: {project!r}")
    return project


def hosts_path():
    if platform.system() == "Windows":
        return r"C:\Windows\System32\drivers\etc\hosts"
    return "/etc/hosts"


def is_admin():
    if platform.system() == "Windows":
        import ctypes

        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return os.geteuid() == 0


def validate_entries(entries):
    if not isinstance(entries, list):
        sys.exit("error: 'entries' must be an array")
    seen = []
    for entry in entries:
        if not isinstance(entry, str) or not entry.strip():
            sys.exit(f"error: 'entries' must contain non-empty strings: {entry!r}")
        name = entry.strip()
        if name not in seen:
            seen.append(name)
    return seen


def validate_target_ip(value):
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        sys.exit(f"error: 'target_ip' is not a valid IP address: {value!r}")


def read_config(path):
    if not os.path.exists(path):
        sys.exit(f"error: {path} not found in current directory")
    with open(path, encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            sys.exit(f"error: {path} is not valid JSON: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"error: {path} must be a JSON object")
    if "target_ip" not in data:
        sys.exit(f"error: {path} is missing required field 'target_ip'")
    target_ip = validate_target_ip(data["target_ip"])
    entries = validate_entries(data.get("entries", []))
    project = validate_project(data["project"]) if data.get("project") else None
    return target_ip, entries, project


def read_hosts(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def split_block(content, project=None):
    """Return (before, after, found). before/after are the content on each
    side of the managed block; found is whether the block is present.

    When a project is given, only that project's block is matched; without
    one, only the plain (unscoped) block matches. Other projects' blocks are
    left untouched."""
    start_marker, end_marker = _markers(project)
    start_match = re.search(rf"^{re.escape(start_marker)}$", content, re.MULTILINE)
    if not start_match:
        return content, "", False
    end_match = re.search(
        rf"^{re.escape(end_marker)}$", content[start_match.end() :], re.MULTILINE
    )
    if not end_match:
        return content, "", False
    before = content[: start_match.start()]
    after = content[start_match.end() + end_match.end() :]
    return before, after, True


def build_block(target_ip, entries, project=None):
    start_marker, end_marker = _markers(project)
    lines = [start_marker]
    lines.extend(f"{target_ip} {entry}" for entry in entries)
    lines.append(end_marker)
    return "\n".join(lines)


def render(before, block, after):
    parts = [before.rstrip("\n")]
    parts.append(block)
    tail = after.strip("\n")
    if tail:
        parts.append(tail)
    return "\n\n".join(parts) + "\n"


def apply_action(target_ip, entries, path, to_stdout, project=None):
    content = read_hosts(path)
    before, after, _ = split_block(content, project)
    new_content = render(before, build_block(target_ip, entries, project), after)
    if to_stdout:
        sys.stdout.write(new_content)
        return
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new_content)
    print(f"apply: {len(entries)} entries written to {path}")


def remove_action(path, to_stdout, project=None):
    content = read_hosts(path)
    before, after, found = split_block(content, project)
    if not found:
        print("remove: no managed block found, nothing to do")
        return
    new_content = (before + after).strip("\n") + "\n"
    if to_stdout:
        sys.stdout.write(new_content)
        return
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(new_content)
    print(f"remove: managed block removed from {path}")


def status_action(target_ip, entries, path, project=None):
    content = read_hosts(path)
    _, _, found = split_block(content, project)
    if project:
        print(f"project: {project}")
    print(f"hosts file: {path}")
    print(f"managed block: {'present' if found else 'absent'}")
    for entry in entries:
        pattern = re.compile(
            rf"^\s*{re.escape(target_ip)}\s+{re.escape(entry)}(?:\s|$)", re.MULTILINE
        )
        present = bool(pattern.search(content))
        print(f"  {'ok' if present else 'missing'}  {entry}")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="hostsctl.py",
        description="Manage the managed block in the system hosts file.",
    )
    parser.add_argument("action", choices=["apply", "remove", "status"])
    parser.add_argument("--stdout", action="store_true",
                        help="write modified hosts to stdout instead of the file")
    parser.add_argument("--target-ip",
                        help="target IP address (overrides hostctl.json)")
    parser.add_argument("--entry", action="append", default=[],
                        help="hosts entry to manage (repeatable)")
    parser.add_argument("--project", default=None,
                        help="project name scoping the managed block (optional)")
    parser.add_argument("--config", default=None,
                        help="path to hostctl.json (defaults to ./hostctl.json)")
    return parser.parse_args(argv)


def resolve_config(ns):
    if ns.target_ip is not None:
        target_ip = validate_target_ip(ns.target_ip)
        entries = validate_entries(ns.entry)
        project = validate_project(ns.project) if ns.project else None
        return target_ip, entries, project
    config_path = ns.config or os.path.join(os.getcwd(), CONFIG_FILE)
    target_ip, entries, project = read_config(config_path)
    if ns.project:
        project = validate_project(ns.project)
    return target_ip, entries, project


def main(argv):
    ns = parse_args(argv[1:])
    action = ns.action
    to_stdout = ns.stdout

    path = hosts_path()

    if action != "status" and not to_stdout and not is_admin():
        if platform.system() == "Windows":
            sys.exit(
                "error: administrator privileges required. Re-run from an elevated prompt."
            )
        sys.exit(
            "error: root required. Re-run with: sudo python3 hostsctl.py "
            + " ".join(argv[1:])
        )

    target_ip, entries, project = resolve_config(ns)

    if action == "apply":
        apply_action(target_ip, entries, path, to_stdout, project)
    elif action == "remove":
        remove_action(path, to_stdout, project)
    else:
        status_action(target_ip, entries, path, project)


if __name__ == "__main__":
    main(sys.argv)
