"""Canonical tree hashing (``gaara-tree-v1``).

The framing is defined in docs/SPEC.md §4.3. Length prefixes make it unambiguous;
paths are ordered by their UTF-8 bytes, never by locale. mtime, uid, gid and ACLs are
excluded on purpose; the POSIX executable bit is included because it changes the
nature of a file.
"""

from __future__ import annotations

import hashlib
import os
import stat
import struct
from collections.abc import Iterator
from pathlib import Path

HEADER = b"gaara-tree-v1\x00"
IGNORED_DIRS = frozenset({".git", ".hg", ".svn", ".bzr", "__pycache__"})
CHUNK = 1 << 20


class TreeHashError(Exception):
    """Raised when a tree cannot be hashed deterministically."""


def _iter_regular_files(root: Path) -> Iterator[tuple[str, Path, os.stat_result]]:
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if name not in IGNORED_DIRS)
        for name in dirnames:
            if (Path(dirpath) / name).is_symlink():
                msg = f"symlink directory not allowed: {Path(dirpath) / name}"
                raise TreeHashError(msg)
        for name in filenames:
            full = Path(dirpath) / name
            info = full.lstat()
            if stat.S_ISLNK(info.st_mode):
                msg = f"symlink not allowed: {full}"
                raise TreeHashError(msg)
            if not stat.S_ISREG(info.st_mode):
                msg = f"special file not allowed: {full}"
                raise TreeHashError(msg)
            yield full.relative_to(root).as_posix(), full, info


def digest_directory(root: Path | str) -> str:
    """Return ``sha256:<hex>`` for a directory tree using ``gaara-tree-v1``."""
    base = Path(root)
    if base.is_symlink():
        msg = f"symlink root not allowed: {base}"
        raise TreeHashError(msg)
    if not base.is_dir():
        msg = f"not a directory: {base}"
        raise TreeHashError(msg)

    files = sorted(_iter_regular_files(base), key=lambda item: item[0].encode())

    hasher = hashlib.sha256()
    hasher.update(HEADER)
    hasher.update(struct.pack(">I", len(files)))
    for relative, full, info in files:
        encoded = relative.encode()
        hasher.update(struct.pack(">I", len(encoded)))
        hasher.update(encoded)
        hasher.update(b"\x01")  # file type: regular file
        hasher.update(struct.pack(">Q", info.st_size))
        hasher.update(b"\x01" if info.st_mode & stat.S_IXUSR else b"\x00")
        with full.open("rb") as handle:
            while chunk := handle.read(CHUNK):
                hasher.update(chunk)
    return f"sha256:{hasher.hexdigest()}"
