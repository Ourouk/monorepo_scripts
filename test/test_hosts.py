"""Unit tests for devstack's hosts block detection (temp file, no root)."""

from __future__ import annotations

from devstack.hosts import hosts_injected


def _block(project: str) -> str:
    tag = f" [{project}]" if project else ""
    return (
        f"# --- hostsctl start{tag} ---\n"
        "127.0.0.1 api.local\n"
        f"# --- hostsctl end{tag} ---\n"
    )


def test_hosts_injected_when_block_present(tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n" + _block("MYSTACK"), encoding="utf-8")
    assert hosts_injected("MYSTACK", str(path)) is True


def test_hosts_injected_false_when_absent(tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    assert hosts_injected("MYSTACK", str(path)) is False


def test_hosts_injected_scoped_per_project(tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text(_block("ALPHA") + _block("BETA"), encoding="utf-8")
    assert hosts_injected("ALPHA", str(path)) is True
    assert hosts_injected("BETA", str(path)) is True
    assert hosts_injected("GAMMA", str(path)) is False


def test_hosts_injected_handles_missing_file(tmp_path) -> None:
    assert hosts_injected("X", str(tmp_path / "nope")) is False
