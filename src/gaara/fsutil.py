"""Portable durability helpers: atomic writes, directory fsync, advisory locks."""

from __future__ import annotations

import contextlib
import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class LockTimeoutError(Exception):
    """Raised when an advisory lock cannot be acquired in time."""


def fsync_dir(path: Path) -> None:
    if os.name == "nt":
        # Windows has no os.O_DIRECTORY and cannot open+fsync a directory.
        return
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def replace_path(temp: Path, target: Path) -> None:
    """``os.replace`` with an actionable error when ``target`` is locked.

    On Windows an open handle on ``target`` (an editor, the OpenCode host) makes
    ``os.replace`` raise ``PermissionError``. Drop the leftover ``temp`` and re-raise
    with a clear message instead of a bare ``[WinError 5]``.
    """
    try:
        os.replace(temp, target)
    except PermissionError as error:
        with contextlib.suppress(OSError):
            if temp.is_dir():
                shutil.rmtree(temp, ignore_errors=True)
            else:
                temp.unlink()
        msg = (
            f"could not replace {target}: permission denied — close the file or the "
            "OpenCode host/editor using it and retry"
        )
        raise PermissionError(msg) from error


def atomic_write_bytes(path: Path, data: bytes, *, mode: int = 0o644) -> None:
    """Write ``data`` to ``path`` atomically on the same filesystem."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    flags = os.O_CREAT | os.O_WRONLY | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    fd = os.open(tmp, flags, mode)
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(tmp, mode)
    replace_path(tmp, path)
    fsync_dir(path.parent)


def atomic_write_text(path: Path, text: str, *, mode: int = 0o644) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), mode=mode)


if os.name == "nt":

    def _try_lock(handle) -> bool:
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            # msvcrt signals contention (and other failures) as OSError.
            return False

    def _unlock(handle) -> None:
        with contextlib.suppress(OSError):
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

else:

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False

    def _unlock(fd: int) -> None:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)


@contextlib.contextmanager
def file_lock(lock_path: Path, *, timeout: float = 10.0) -> Iterator[None]:
    """Exclusive advisory lock with a bounded, predictable wait."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    handle = lock_path.open("a+b")
    # POSIX locks act on a file descriptor; Windows locks act on the handle.
    target = handle if os.name == "nt" else handle.fileno()
    deadline = time.monotonic() + timeout
    try:
        while not _try_lock(target):
            if time.monotonic() >= deadline:
                msg = f"could not acquire lock {lock_path} within {timeout}s"
                raise LockTimeoutError(msg) from None
            time.sleep(0.05)
        yield
    finally:
        try:
            _unlock(target)
        finally:
            handle.close()
