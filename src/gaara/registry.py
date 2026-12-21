"""Component registry: the desired-state record for each discovered/snapshotted item.

One JSON file per component, written atomically under an advisory lock. Paths are
resolved from ``Paths`` so tests never touch a real profile.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from gaara.fsutil import atomic_write_text, file_lock
from gaara.paths import Paths
from gaara.timeutil import utcnow

if TYPE_CHECKING:
    from gaara.discovery import Candidate

SCHEMA_VERSION = 1


__all__ = [
    "Component",
    "SCHEMA_VERSION",
    "component_file",
    "from_candidate",
    "legacy_enabled",
    "list_components",
    "load",
    "match_ref",
    "remove",
    "resolve",
    "save",
    "utcnow",
]


@dataclass(slots=True)
class Component:
    id: str
    kind: str
    name: str
    description: str | None = None
    tags: list[str] = field(default_factory=list)
    category: str | None = None
    origin: str = "local"
    scope: str = "global"
    provenance: str = "unknown"
    source_path: str | None = None
    digest: str | None = None
    lifecycle: str = "discovered"
    audit_status: str = "not_audited"
    findings: list[dict[str, Any]] = field(default_factory=list)
    scanner_version: str | None = None
    ruleset_version: str | None = None
    findings_digest: str | None = None
    audited_at: str | None = None
    snapshot_at: str | None = None
    created_at: str = field(default_factory=utcnow)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["schema_version"] = SCHEMA_VERSION
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Component:
        data = {key: value for key, value in payload.items() if key != "schema_version"}
        data.pop("enabled", None)  # legacy pre-profile flag; the profile now owns it
        return cls(**data)

    @property
    def blocking(self) -> bool:
        return self.audit_status in {"blocked", "approval_required", "modified_since_audit"}

    @property
    def activatable(self) -> bool:
        return self.audit_status in {
            "audited_no_findings",
            "audited_with_findings",
            "approved_by_user",
        }


def component_file(paths: Paths, component_id: str) -> Path:
    return paths.components_dir / f"{component_id.replace('/', '__')}.json"


def save(paths: Paths, component: Component) -> None:
    paths.components_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(component.to_dict(), indent=2, sort_keys=True, ensure_ascii=False)
    with file_lock(paths.locks_dir / "state.lock"):
        atomic_write_text(component_file(paths, component.id), payload + "\n")


def load(paths: Paths, component_id: str) -> Component | None:
    path = component_file(paths, component_id)
    if not path.is_file():
        return None
    return Component.from_dict(json.loads(path.read_text(encoding="utf-8")))


def legacy_enabled(paths: Paths, component_id: str) -> bool | None:
    """Read the legacy ``enabled`` flag from a raw component JSON file.

    The profile is the single source of truth for *enabled* (docs/SPEC.md §8/§11); a
    store record may still carry the pre-profile flag. Returns ``None`` when the file
    is absent, unreadable, or holds no ``enabled`` key.
    """
    path = component_file(paths, component_id)
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or "enabled" not in payload:
        return None
    return bool(payload["enabled"])


def list_components(paths: Paths) -> list[Component]:
    if not paths.components_dir.is_dir():
        return []
    components = [
        Component.from_dict(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(paths.components_dir.glob("*.json"))
    ]
    return sorted(components, key=lambda component: component.id)


def remove(paths: Paths, component_id: str) -> bool:
    """Delete the registry JSON for ``component_id`` under the state lock.

    Only managed state is touched: the external source directory is never deleted.
    Returns ``True`` when a record existed and was removed.
    """
    path = component_file(paths, component_id)
    with file_lock(paths.locks_dir / "state.lock"):
        if not path.is_file():
            return False
        path.unlink()
        return True


def from_candidate(candidate: Candidate) -> Component:
    """Convert a discovery candidate into a (not yet snapshotted) record."""
    return Component(
        id=candidate.id,
        kind=candidate.kind.value,
        name=candidate.name,
        description=candidate.description,
        tags=list(candidate.meta.tags),
        category=candidate.meta.category,
        origin=candidate.origin,
        scope=candidate.scope.value,
        provenance=candidate.provenance.value,
        source_path=str(candidate.source_path),
    )


def resolve(
    paths: Paths, component_id: str, project_root: Path | str | None = None
) -> Component | None:
    """Return the registry record, falling back to a discovered candidate."""
    from gaara.discovery import discover

    record = load(paths, component_id)
    if record is not None:
        return record
    candidate = discover(paths, project_root).get(component_id)
    if candidate is not None:
        return from_candidate(candidate)
    return None


def match_ref(ref: str, candidates: Iterable[str]) -> list[str]:
    """Match a component reference against ids: exact id first, else unique slug suffix.

    ``candidates`` are component ids (e.g. ``builtin/orchestrator``). Returns a sorted
    list of matches: one element means the ref resolves, empty means unknown, and more
    than one means ambiguous. Callers report the outcome; this never guesses.
    """
    ids = sorted(set(candidates))
    if ref in ids:
        return [ref]
    return [component_id for component_id in ids if component_id.split("/", 1)[-1] == ref]
