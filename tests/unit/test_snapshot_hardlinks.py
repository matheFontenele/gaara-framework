"""Snapshot store: hardlink rejection opt-out for first-party builtin packs."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from conftest import make_symlink

from gaara.paths import Paths
from gaara.store import SnapshotError, snapshot


def make_hardlink(link_path: Path, target: Path) -> Path:
    """Create a hardlink, skipping the test where the filesystem forbids it."""
    try:
        os.link(target, link_path)
    except (OSError, NotImplementedError):
        pytest.skip("hardlink creation not permitted on this filesystem")
    return link_path


def make_source(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "SKILL.md").write_bytes(b"# Skill\n")
    return root


def test_hardlink_rejected_by_default(paths: Paths, tmp_path: Path) -> None:
    source = make_source(tmp_path / "src")
    make_hardlink(source / "copy.md", source / "SKILL.md")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths)
    assert error.value.code == "hardlink"


def test_hardlink_allowed_for_builtin_pack(paths: Paths, tmp_path: Path) -> None:
    source = make_source(tmp_path / "src")
    make_hardlink(source / "copy.md", source / "SKILL.md")
    result = snapshot(source, paths, allow_hardlinks=True)
    assert result.file_count == 2
    assert (result.path / "copy.md").read_bytes() == b"# Skill\n"


def test_symlink_still_rejected_when_hardlinks_allowed(paths: Paths, tmp_path: Path) -> None:
    source = make_source(tmp_path / "src")
    make_symlink(source / "link.md", source / "SKILL.md")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths, allow_hardlinks=True)
    assert error.value.code == "symlink"
