"""Snapshot store: limits, rejection rules and immutability."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from conftest import make_symlink

from gaara.hashing import digest_directory
from gaara.paths import Paths
from gaara.store import Limits, SnapshotError, snapshot


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Paths:
    monkeypatch.setenv("GAARA_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("GAARA_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("GAARA_STATE_HOME", str(tmp_path / "state"))
    resolved = Paths.resolve()
    resolved.ensure()
    return resolved


def make_skill(root: Path, name: str = "SKILL.md", content: bytes = b"# Skill\n") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(content)
    return root


def test_snapshot_copies_and_hashes(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src", content=b"# Hello\n")
    result = snapshot(source, paths)
    assert result.file_count == 1
    assert result.path == paths.store_root / result.hex
    assert (result.path / "SKILL.md").read_bytes() == b"# Hello\n"
    assert digest_directory(result.path) == result.digest


def test_second_snapshot_is_reused(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src")
    first = snapshot(source, paths)
    second = snapshot(source, paths)
    assert first.digest == second.digest
    assert first.path == second.path


def test_source_is_never_modified(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src")
    before = sorted(path.name for path in source.iterdir())
    snapshot(source, paths)
    assert sorted(path.name for path in source.iterdir()) == before


def test_symlink_rejected(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src")
    make_symlink(source / "link.md", source / "SKILL.md")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths)
    assert error.value.code == "symlink"


def test_hardlink_rejected(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src")
    os.link(source / "SKILL.md", source / "copy.md")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths)
    assert error.value.code == "hardlink"


def test_file_size_limit(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src", content=b"x" * 64)
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths, Limits(max_file_bytes=16))
    assert error.value.code == "file_too_large"


def test_total_size_limit(paths: Paths, tmp_path: Path) -> None:
    source = make_skill(tmp_path / "src", content=b"x" * 32)
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths, Limits(max_total_bytes=16))
    assert error.value.code == "total_too_large"


def test_file_count_limit(paths: Paths, tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    for index in range(5):
        (source / f"f{index}.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths, Limits(max_files=3))
    assert error.value.code == "too_many_files"


def test_depth_limit(paths: Paths, tmp_path: Path) -> None:
    source = tmp_path / "src"
    deep = source / "a" / "b" / "c"
    deep.mkdir(parents=True)
    (deep / "file.txt").write_text("x", encoding="utf-8")
    with pytest.raises(SnapshotError) as error:
        snapshot(source, paths, Limits(max_depth=1))
    assert error.value.code == "too_deep"
