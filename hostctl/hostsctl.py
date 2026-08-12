#!/usr/bin/env python3
"""hostsctl.py - add/remove DNS entries in the system hosts file.

External modification tool, meant to be run as root. Stateless: the managed
block in the hosts file is rebuilt from the inline --target-ip / --entry
arguments. No config file, no backups, no state.
"""

import argparse
import ipaddress
import os
import platform
import re
import sys
import tempfile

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


def read_hosts(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def split_block(content, project=None):
    """Return (before, after, found). before/after are the content on each
    side of the managed block; found is whether a block is present.

    When a project is given, only that project's block is matched; without
    one, only the plain (unscoped) block matches. Other projects' blocks are
    left untouched.

    Repairs orphaned start markers: a start marker with no matching end is
    treated as extending to the end of the file, so apply/remove replace it
    instead of leaving a corrupted block (or appending a second one)."""
    start_marker, end_marker = _markers(project)
    start_match = re.search(rf"^{re.escape(start_marker)}$", content, re.MULTILINE)
    if not start_match:
        return content, "", False
    end_match = re.search(
        rf"^{re.escape(end_marker)}$", content[start_match.end() :], re.MULTILINE
    )
    if end_match:
        before = content[: start_match.start()]
        after = content[start_match.end() + end_match.end() :]
        return before, after, True
    return content[: start_match.start()], "", True


def _atomic_write(path, content):
    """Atomically replace `path` with `content`.

    The replacement is written to a temp file in the same directory and moved
    over the target with os.replace, so a crash can never leave a half-written
    hosts file. Symlinks are resolved first (some systems symlink /etc/hosts)
    so the target file itself is replaced, not the link, and the original
    permissions/ownership are preserved."""
    real = os.path.realpath(path)
    try:
        st = os.stat(real)
    except OSError:
        st = None
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(real), prefix=".hostsctl-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        if st is not None:
            os.chmod(tmp, st.st_mode)
            if hasattr(os, "chown"):
                try:
                    os.chown(tmp, st.st_uid, st.st_gid)
                except OSError:
                    pass
        os.replace(tmp, real)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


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
    _atomic_write(path, new_content)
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
    _atomic_write(path, new_content)
    print(f"remove: managed block removed from {path}")


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="hostsctl.py",
        description="Add/remove DNS entries in the system hosts file. Run as root.",
    )
    parser.add_argument("action", choices=["apply", "remove"])
    parser.add_argument("--stdout", action="store_true",
                        help="print the resulting hosts content instead of writing")
    parser.add_argument("--target-ip",
                        help="IP address to map the entries to (required for apply)")
    parser.add_argument("--entry", action="append", default=[],
                        help="hostname to add (repeatable)")
    parser.add_argument("--project", default=None,
                        help="project name scoping the managed block (optional)")
    return parser.parse_args(argv)


def main(argv):
    ns = parse_args(argv[1:])
    path = hosts_path()

    if not ns.stdout and not is_admin():
        if platform.system() == "Windows":
            sys.exit(
                "error: administrator privileges required. Re-run from an elevated prompt."
            )
        sys.exit(
            "error: root required. Re-run with: sudo python3 hostsctl.py "
            + " ".join(argv[1:])
        )

    target_ip = validate_target_ip(ns.target_ip) if ns.target_ip else None
    entries = validate_entries(ns.entry)
    project = validate_project(ns.project) if ns.project else None

    if ns.action == "apply":
        if target_ip is None:
            sys.exit("error: --target-ip is required for apply")
        if not entries:
            sys.exit("error: at least one --entry is required for apply")
        apply_action(target_ip, entries, path, ns.stdout, project)
    else:
        remove_action(path, ns.stdout, project)


if __name__ == "__main__":
    main(sys.argv)
