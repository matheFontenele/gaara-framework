"""Content-addressed snapshot store (docs/SPEC.md §4–§5).

Invariant: the store only ever contains what was hashed. A snapshot is written to a
temporary directory, hashed there, and only then renamed to ``<store>/sha256/<hex>``.
"""

from __future__ import annotations

import os
import secrets
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from gaara.fsutil import fsync_dir, replace_path
from gaara.hashing import IGNORED_DIRS, digest_directory
from gaara.paths import Paths

MAX_FILES = 500
MAX_TOTAL_BYTES = 25 * 1024 * 1024
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_DEPTH = 12


class SnapshotError(Exception):
    """Snapshot rejected. ``code`` is a stable machine-readable reason."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class Limits:
    max_files: int = MAX_FILES
    max_total_bytes: int = MAX_TOTAL_BYTES
    max_file_bytes: int = MAX_FILE_BYTES
    max_depth: int = MAX_DEPTH


DEFAULT_LIMITS = Limits()


@dataclass(frozen=True, slots=True)
class Entry:
    path: str
    source: Path
    executable: bool
    size: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    digest: str
    path: Path
    file_count: int
    total_bytes: int

    @property
    def hex(self) -> str:
        return self.digest.removeprefix("sha256:")


def collect(
    root: Path | str, limits: Limits = DEFAULT_LIMITS, *, allow_hardlinks: bool = False
) -> list[Entry]:
    """Validate and enumerate a component tree without copying anything.

    ``allow_hardlinks`` skips the hardlink rejection for first-party builtin packs,
    whose install (`uv`) hardlinks files from its cache into ``site-packages``. All
    other checks (symlink, special file, depth, size) still apply.
    """
    base = Path(root)
    if base.is_symlink():
        raise SnapshotError("symlink_source", f"source is a symlink: {base}")
    if not base.is_dir():
        raise SnapshotError("not_a_directory", f"source is not a directory: {base}")

    entries: list[Entry] = []
    total = 0
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if name not in IGNORED_DIRS)
        for name in dirnames:
            candidate = Path(dirpath) / name
            if candidate.is_symlink():
                raise SnapshotError("symlink", f"symlink directory: {candidate}")
            depth = len(candidate.relative_to(base).parts) - 1
            if depth > limits.max_depth:
                raise SnapshotError(
                    "too_deep", f"directory depth exceeds {limits.max_depth}: {candidate}"
                )

        for name in filenames:
            full = Path(dirpath) / name
            info = full.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise SnapshotError("symlink", f"symlink file: {full}")
            if not stat.S_ISREG(info.st_mode):
                raise SnapshotError("special_file", f"not a regular file: {full}")
            if not allow_hardlinks and info.st_nlink != 1:
                raise SnapshotError("hardlink", f"hardlinked file: {full}")

            relative = full.relative_to(base)
            if len(relative.parts) - 1 > limits.max_depth:
                raise SnapshotError("too_deep", f"depth exceeds {limits.max_depth}: {relative}")
            if info.st_size > limits.max_file_bytes:
                raise SnapshotError(
                    "file_too_large",
                    f"{relative} is {info.st_size} bytes (limit {limits.max_file_bytes})",
                )

            total += info.st_size
            if total > limits.max_total_bytes:
                raise SnapshotError(
                    "total_too_large",
                    f"content exceeds {limits.max_total_bytes} bytes",
                )

            entries.append(
                Entry(
                    path=relative.as_posix(),
                    source=full,
                    executable=bool(info.st_mode & stat.S_IXUSR),
                    size=info.st_size,
                )
            )

    if len(entries) > limits.max_files:
        raise SnapshotError("too_many_files", f"{len(entries)} files (limit {limits.max_files})")

    entries.sort(key=lambda entry: entry.path.encode())
    return entries


def store_path(paths: Paths, digest: str) -> Path:
    return paths.store_root / digest.removeprefix("sha256:")


def revalidate(paths: Paths, digest: str) -> Path:
    """Return the snapshot path, raising if the stored bytes no longer match."""
    target = store_path(paths, digest)
    if not target.is_dir():
        raise SnapshotError("store_missing", f"snapshot not found in store: {digest}")
    actual = digest_directory(target)
    if actual != digest:
        raise SnapshotError("store_corrupt", f"store digest mismatch: {digest} != {actual}")
    return target


def _copy_entry(entry: Entry, destination: Path) -> None:
    target = destination / entry.path
    target.parent.mkdir(parents=True, exist_ok=True)
    with entry.source.open("rb") as source, target.open("wb") as sink:
        shutil.copyfileobj(source, sink)
        sink.flush()
        os.fsync(sink.fileno())
    os.chmod(target, 0o755 if entry.executable else 0o644)


def snapshot(
    root: Path | str,
    paths: Paths,
    limits: Limits = DEFAULT_LIMITS,
    *,
    allow_hardlinks: bool = False,
) -> Snapshot:
    """Copy a validated tree into the immutable store and return its digest."""
    entries = collect(root, limits, allow_hardlinks=allow_hardlinks)
    paths.store_root.mkdir(parents=True, exist_ok=True)

    temp = paths.store_root / f".tmp-{os.getpid()}-{secrets.token_hex(6)}"
    temp.mkdir()
    try:
        for entry in entries:
            _copy_entry(entry, temp)
        fsync_dir(temp)
        digest = digest_directory(temp)
        final = store_path(paths, digest)

        if final.exists():
            actual = digest_directory(final)
            if actual != digest:
                raise SnapshotError("store_corrupt", f"existing snapshot is corrupt: {digest}")
            shutil.rmtree(temp)
        else:
            replace_path(temp, final)
            fsync_dir(paths.store_root)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise

    return Snapshot(
        digest=digest,
        path=final,
        file_count=len(entries),
        total_bytes=sum(entry.size for entry in entries),
    )
