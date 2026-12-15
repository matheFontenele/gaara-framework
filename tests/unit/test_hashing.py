"""Canonical hashing: determinism, executable bit, and rejection of symlinks."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

import pytest
from conftest import make_symlink

from gaara.hashing import TreeHashError, digest_directory

VECTOR_FILES: tuple[tuple[str, bytes], ...] = (
    ("SKILL.md", b"---\nname: vector\ndescription: frozen hash vector\n---\n# Vector\n"),
    ("refs/notes.txt", b"notes\n"),
    ("scripts/check.py", b"print('ok')\n"),
)


def write(path: Path, data: bytes, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.chmod(path, 0o755 if executable else 0o644)


def build_vector_tree(root: Path, *, executable: bool) -> None:
    for relative, data in VECTOR_FILES:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        mode = 0o755 if relative == "scripts/check.py" and executable else 0o644
        os.chmod(target, mode)


def test_digest_is_deterministic(tmp_path: Path) -> None:
    write(tmp_path / "SKILL.md", b"# A\n")
    write(tmp_path / "scripts/run.py", b"print(1)\n", executable=True)
    first = digest_directory(tmp_path)
    second = digest_directory(tmp_path)
    assert first == second
    assert first.startswith("sha256:")
    assert len(first) == len("sha256:") + 64


def test_creation_order_does_not_matter(tmp_path: Path) -> None:
    left = tmp_path / "left"
    right = tmp_path / "right"
    write(left / "a.txt", b"a")
    write(left / "b.txt", b"b")
    write(right / "b.txt", b"b")
    write(right / "a.txt", b"a")
    assert digest_directory(left) == digest_directory(right)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX exec bit")
def test_executable_bit_changes_digest(tmp_path: Path) -> None:
    write(tmp_path / "run.sh", b"echo hi\n", executable=False)
    plain = digest_directory(tmp_path)
    os.chmod(tmp_path / "run.sh", 0o755)
    executable = digest_directory(tmp_path)
    assert plain != executable


def test_mtime_does_not_change_digest(tmp_path: Path) -> None:
    write(tmp_path / "a.txt", b"a")
    before = digest_directory(tmp_path)
    os.utime(tmp_path / "a.txt", (1_000_000, 1_000_000))
    assert digest_directory(tmp_path) == before


def test_git_directory_is_ignored(tmp_path: Path) -> None:
    write(tmp_path / "a.txt", b"a")
    before = digest_directory(tmp_path)
    write(tmp_path / ".git/config", b"[remote]\n")
    assert digest_directory(tmp_path) == before


def test_symlink_is_rejected(tmp_path: Path) -> None:
    write(tmp_path / "a.txt", b"a")
    make_symlink(tmp_path / "link.txt", tmp_path / "a.txt")
    with pytest.raises(TreeHashError):
        digest_directory(tmp_path)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX exec bit")
def test_frozen_vector() -> None:
    """The canonical vector must stay byte-stable across refactors."""
    vector_path = Path(__file__).resolve().parents[1] / "fixtures" / "hash" / "gaara-tree-v1.json"
    vector = json.loads(vector_path.read_text(encoding="utf-8"))
    assert vector["header"] == "gaara-tree-v1"

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        build_vector_tree(root, executable=True)
        assert digest_directory(root) == vector["digest_exec"]

    with tempfile.TemporaryDirectory() as raw:
        root = Path(raw)
        build_vector_tree(root, executable=False)
        assert digest_directory(root) == vector["digest_plain"]
