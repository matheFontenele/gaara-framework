"""Portable fsutil: atomic writes, directory fsync, and advisory locks."""

from __future__ import annotations

from pathlib import Path

import pytest

from gaara import fsutil


def test_atomic_write_round_trip(tmp_path: Path) -> None:
    target = tmp_path / "a.txt"
    fsutil.atomic_write_text(target, "oi")
    assert target.read_text(encoding="utf-8") == "oi"

    binary = tmp_path / "b.bin"
    fsutil.atomic_write_bytes(binary, b"\x00\x01")
    assert binary.read_bytes() == b"\x00\x01"


def test_fsync_dir_does_not_raise(tmp_path: Path) -> None:
    fsutil.fsync_dir(tmp_path)  # no-op on Windows, real fsync on POSIX


def test_lock_exclusive_timeout(tmp_path: Path) -> None:
    lock = tmp_path / "l.lock"

    def try_acquire() -> None:
        with fsutil.file_lock(lock, timeout=0.2):
            pass

    with fsutil.file_lock(lock, timeout=0.2), pytest.raises(fsutil.LockTimeoutError):
        try_acquire()


def test_lock_released_then_reacquired(tmp_path: Path) -> None:
    lock = tmp_path / "l.lock"
    with fsutil.file_lock(lock):
        pass
    with fsutil.file_lock(lock, timeout=1):
        pass
