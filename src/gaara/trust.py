"""Explicit project trust (docs/SPEC.md §13).

Trust authorizes *reading* a project's `.gaara/` directory. It never approves components.
The registry lives outside the repository, bound to the canonical path and the git remote
(for provenance-aware identity), so moving or re-pointing a clone requires new consent.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from gaara.fsutil import atomic_write_text, file_lock
from gaara.paths import Paths
from gaara.timeutil import utcnow

IDENTITY_PREFIX = b"gaara-project-v1\x00"
SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class TrustEntry:
    path: str
    identity: str
    trusted_at: str
    trusted_by: str


def git_remote(project: Path) -> str | None:
    """Read ``remote.origin.url`` from ``.git/config`` without invoking git."""
    config = project / ".git" / "config"
    if not config.is_file() or config.is_symlink():
        return None
    section = None
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(("#", ";")):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].strip()
            continue
        if section == 'remote "origin"' and "=" in line:
            key, _, value = line.partition("=")
            if key.strip() == "url":
                return value.strip() or None
    return None


def canonical(project: Path | str) -> Path:
    return Path(project).expanduser().resolve()


def project_identity(project: Path | str) -> str:
    path = canonical(project)
    remote = git_remote(path) or ""
    digest = hashlib.sha256()
    digest.update(IDENTITY_PREFIX)
    digest.update(str(path).encode())
    digest.update(b"\x00")
    digest.update(remote.encode())
    return f"sha256:{digest.hexdigest()}"


def _store_path(paths: Paths) -> Path:
    return paths.state / "trust.json"


def load(paths: Paths) -> list[TrustEntry]:
    path = _store_path(paths)
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return [TrustEntry(**entry) for entry in payload.get("projects", [])]


def _save(paths: Paths, entries: list[TrustEntry]) -> None:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "projects": [asdict(entry) for entry in entries],
    }
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    paths.state.mkdir(parents=True, exist_ok=True)
    with file_lock(paths.locks_dir / "state.lock"):
        atomic_write_text(_store_path(paths), text)


def find(paths: Paths, project: Path | str) -> TrustEntry | None:
    path = str(canonical(project))
    for entry in load(paths):
        if entry.path == path:
            return entry
    return None


def is_trusted(paths: Paths, project: Path | str) -> bool:
    entry = find(paths, project)
    return entry is not None and entry.identity == project_identity(project)


def trust(paths: Paths, project: Path | str, *, by: str = "user") -> TrustEntry:
    target = canonical(project)
    if not target.is_dir():
        msg = f"not a directory: {target}"
        raise NotADirectoryError(msg)
    entry = TrustEntry(
        path=str(target),
        identity=project_identity(target),
        trusted_at=utcnow(),
        trusted_by=by,
    )
    entries = [item for item in load(paths) if item.path != entry.path]
    entries.append(entry)
    _save(paths, entries)
    return entry


def untrust(paths: Paths, project: Path | str) -> bool:
    target = str(canonical(project))
    entries = load(paths)
    kept = [entry for entry in entries if entry.path != target]
    if len(kept) == len(entries):
        return False
    _save(paths, kept)
    return True


def status(paths: Paths, project: Path | str) -> dict[str, object]:
    target = canonical(project)
    entry = find(paths, target)
    current = project_identity(target)
    return {
        "path": str(target),
        "identity": current,
        "trusted": entry is not None and entry.identity == current,
        "recorded_identity": entry.identity if entry else None,
        "requires_re_trust": entry is not None and entry.identity != current,
        "has_project_dir": (target / ".gaara").exists() or (target / ".gaara").is_symlink(),
    }
