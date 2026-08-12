"""Unit tests for hostctl/hostsctl.py block editing (temp files only)."""

from __future__ import annotations

import pytest


def test_validate_project_accepts_plain_names(hostsctl) -> None:
    assert hostsctl.validate_project(" med2go ") == "med2go"


@pytest.mark.parametrize("bad", ["", "  ", "a\nb", "a[b", "a]b"])
def test_validate_project_rejects_invalid_names(hostsctl, bad) -> None:
    with pytest.raises(SystemExit):
        hostsctl.validate_project(bad)


def test_validate_entries_dedups_and_trims(hostsctl) -> None:
    assert hostsctl.validate_entries([" api.local ", "api.local", "app.local"]) == [
        "api.local",
        "app.local",
    ]


def test_validate_entries_rejects_non_strings(hostsctl) -> None:
    with pytest.raises(SystemExit):
        hostsctl.validate_entries(["ok", 42])


def test_validate_target_ip(hostsctl) -> None:
    assert hostsctl.validate_target_ip("127.0.0.1") == "127.0.0.1"
    with pytest.raises(SystemExit):
        hostsctl.validate_target_ip("not-an-ip")


def test_split_block_not_found(hostsctl) -> None:
    content = "127.0.0.1 localhost\n"
    before, after, found = hostsctl.split_block(content)
    assert (before, after, found) == (content, "", False)


def test_split_block_extracts_managed_block(hostsctl) -> None:
    content = (
        "127.0.0.1 localhost\n"
        "# --- hostsctl start ---\n"
        "127.0.0.1 app.local\n"
        "# --- hostsctl end ---\n"
        "::1 ip6-localhost\n"
    )
    before, after, found = hostsctl.split_block(content)
    assert found is True
    assert before == "127.0.0.1 localhost\n"
    assert after == "\n::1 ip6-localhost\n"  # trailing newline kept; render() strips it


def test_split_block_repairs_orphaned_start_marker(hostsctl) -> None:
    content = "127.0.0.1 localhost\n# --- hostsctl start ---\n127.0.0.1 app.local\n"
    before, after, found = hostsctl.split_block(content)
    assert found is True
    assert before == "127.0.0.1 localhost\n"
    assert after == ""


def test_apply_and_remove_roundtrip(hostsctl, tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n", encoding="utf-8")

    hostsctl.apply_action("127.0.0.1", ["app.local", "api.local"], str(path), False)
    content = path.read_text(encoding="utf-8")
    assert "127.0.0.1 localhost\n" in content
    assert "127.0.0.1 app.local" in content
    assert "127.0.0.1 api.local" in content

    hostsctl.remove_action(str(path), False)
    assert path.read_text(encoding="utf-8") == "127.0.0.1 localhost\n"


def test_apply_is_idempotent(hostsctl, tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n", encoding="utf-8")
    hostsctl.apply_action("127.0.0.1", ["app.local"], str(path), False)
    first = path.read_text(encoding="utf-8")
    hostsctl.apply_action("127.0.0.1", ["app.local"], str(path), False)
    assert path.read_text(encoding="utf-8") == first


def test_projects_own_separate_blocks(hostsctl, tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text("127.0.0.1 localhost\n", encoding="utf-8")

    hostsctl.apply_action("127.0.0.1", ["a.local"], str(path), False, project="ALPHA")
    hostsctl.apply_action("127.0.0.1", ["b.local"], str(path), False, project="BETA")

    hostsctl.remove_action(str(path), False, project="ALPHA")
    content = path.read_text(encoding="utf-8")
    assert "a.local" not in content
    assert "b.local" in content

    hostsctl.remove_action(str(path), False, project="BETA")
    assert "b.local" not in path.read_text(encoding="utf-8")


def test_remove_repairs_orphaned_block(hostsctl, tmp_path) -> None:
    path = tmp_path / "hosts"
    path.write_text(
        "127.0.0.1 localhost\n# --- hostsctl start ---\n127.0.0.1 app.local\n",
        encoding="utf-8",
    )
    hostsctl.remove_action(str(path), False)
    assert path.read_text(encoding="utf-8") == "127.0.0.1 localhost\n"
