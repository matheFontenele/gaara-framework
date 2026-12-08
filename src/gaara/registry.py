"""Component registry: the desired-state record for each discovered/snapshotted item.

One JSON file per component, written atomically under an advisory lock. Paths are
resolved from ``Paths`` so tests never touch a real profile.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from gaara.fsutil import atomic_write_text, file_lock
from gaara.manifest import infer_skill_meta, slugify
from gaara.paths import Paths

SCHEMA_VERSION = 1


def utcnow() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@dataclass(slots=True)
class Component:
    id: str
    kind: str
    name: str
    description: str | None = None
    origin: str = "local"
    scope: str = "global"
    provenance: str = "unknown"
    source_path: str | None = None
    digest: str | None = None
    lifecycle: str = "discovered"
    enabled: bool = False
    audit_status: str = "not_audited"
    findings: list[dict[str, Any]] = field(default_factory=list)
    scanner_version: str | None = None
    ruleset_version: str | None = None
    snapshot_at: str | None = None
    created_at: str = field(default_factory=utcnow)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["schema_version"] = SCHEMA_VERSION
        return payload

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> Component:
        data = {key: value for key, value in payload.items() if key != "schema_version"}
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


def list_components(paths: Paths) -> list[Component]:
    if not paths.components_dir.is_dir():
        return []
    components = [
        Component.from_dict(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(paths.components_dir.glob("*.json"))
    ]
    return sorted(components, key=lambda component: component.id)


def discover_skills(paths: Paths) -> list[Component]:
    """Enumerate ``<config>/skills/*/SKILL.md``. Nothing outside that root is read."""
    found: list[Component] = []
    if not paths.skills_dir.is_dir():
        return found
    for entry in sorted(paths.skills_dir.iterdir()):
        if entry.is_symlink() or not entry.is_dir():
            continue
        if not (entry / "SKILL.md").is_file():
            continue
        slug = slugify(entry.name)
        meta = infer_skill_meta(entry)
        found.append(
            Component(
                id=f"local/{slug}",
                kind="skill",
                name=str(meta["name"]),
                description=meta["description"],
                source_path=str(entry),
            )
        )
    return found


def resolve(paths: Paths, component_id: str) -> Component | None:
    """Return the registry record, falling back to a discovered entry."""
    record = load(paths, component_id)
    if record is not None:
        return record
    for candidate in discover_skills(paths):
        if candidate.id == component_id:
            return candidate
    return None
