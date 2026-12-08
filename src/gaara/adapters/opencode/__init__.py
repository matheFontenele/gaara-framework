"""OpenCode v2 adapter (0C subset).

Materializes a skill snapshot into ``<opencode config>/skills/<id>/`` and records every
generated file in the managed inventory. It never reads the drop-in source and never
edits the user's ``opencode.json``; skills are discovered by convention.

Skills cannot carry a marker comment (YAML frontmatter must be the first bytes of
``SKILL.md``), so the inventory is authoritative. That is a documented limitation.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path

from gaara.fsutil import atomic_write_text, fsync_dir
from gaara.hashing import digest_directory
from gaara.paths import Paths, opencode_config_dir
from gaara.registry import Component, utcnow
from gaara.store import SnapshotError, revalidate, store_path

ADAPTER_VERSION = "0.1.0"
PROFILE_DEFAULT = "default"


class AdapterError(Exception):
    """Install cannot proceed. ``code`` is stable for tests and exit codes."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(slots=True)
class InventoryEntry:
    path: str
    kind: str
    component_id: str
    host_id: str
    content_sha256: str
    source_digest: str
    profile: str
    generated_at: str


@dataclass(slots=True)
class Inventory:
    schema_version: int = 1
    adapter_version: str = ADAPTER_VERSION
    entries: list[InventoryEntry] = field(default_factory=list)

    def for_component(self, component_id: str) -> list[InventoryEntry]:
        return [entry for entry in self.entries if entry.component_id == component_id]

    def managed_host_id(self, host_id: str) -> bool:
        return any(entry.host_id == host_id for entry in self.entries)

    def without_component(self, component_id: str) -> Inventory:
        kept = [entry for entry in self.entries if entry.component_id != component_id]
        return Inventory(
            schema_version=self.schema_version, adapter_version=self.adapter_version, entries=kept
        )


@dataclass(slots=True)
class SkillPlan:
    component_id: str
    host_id: str
    target: Path
    action: str  # create | update | noop
    files: list[str]


def host_id_for(component_id: str, kind: str) -> str:
    _, _, slug = component_id.partition("/")
    return f"gaara-{slug}" if kind == "agent" else slug


def _inventory_path(paths: Paths) -> Path:
    return paths.host_dir / "inventory.json"


def load_inventory(paths: Paths) -> Inventory:
    path = _inventory_path(paths)
    if not path.is_file():
        return Inventory()
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = [InventoryEntry(**entry) for entry in payload.get("entries", [])]
    return Inventory(
        schema_version=payload.get("schema_version", 1),
        adapter_version=payload.get("adapter_version", ADAPTER_VERSION),
        entries=entries,
    )


def _save_inventory(paths: Paths, inventory: Inventory) -> None:
    payload = {
        "schema_version": inventory.schema_version,
        "adapter_version": inventory.adapter_version,
        "generated_at": utcnow(),
        "entries": [asdict(entry) for entry in inventory.entries],
    }
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_text(_inventory_path(paths), text)


def skill_target(paths: Paths, host_id: str) -> Path:
    return opencode_config_dir() / "skills" / host_id


def plan_skill(paths: Paths, component: Component) -> SkillPlan:
    if component.kind != "skill":
        raise AdapterError("wrong_kind", f"{component.id} is a {component.kind}, not a skill")
    if not component.digest:
        raise AdapterError(
            "not_snapshotted", f"{component.id} has no snapshot; run `gaara skill enable` first"
        )
    if not component.enabled:
        raise AdapterError("not_enabled", f"{component.id} is not enabled")
    if not component.activatable:
        raise AdapterError(
            "audit_gate",
            f"{component.id} audit status is {component.audit_status}; "
            "resolve it before installing",
        )

    try:
        source = revalidate(paths, component.digest)
    except SnapshotError as error:
        raise AdapterError(error.code, str(error)) from error

    host_id = host_id_for(component.id, "skill")
    target = skill_target(paths, host_id)
    inventory = load_inventory(paths)
    files = sorted(
        (path.relative_to(source).as_posix() for path in source.rglob("*") if path.is_file()),
    )

    if not target.exists():
        action = "create"
    elif not inventory.managed_host_id(host_id):
        raise AdapterError(
            "unmanaged_target",
            f"{target} already exists and is not managed by GAARA; refusing to overwrite",
        )
    elif digest_directory(target) == component.digest:
        action = "noop"
    else:
        action = "update"

    return SkillPlan(
        component_id=component.id, host_id=host_id, target=target, action=action, files=files
    )


def _file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            hasher.update(chunk)
    return hasher.hexdigest()


def _backup(paths: Paths, target: Path, host_id: str) -> Path:
    stamp = utcnow().replace(":", "").replace("-", "")
    backup_root = paths.host_dir / "backups" / f"{stamp}-{host_id}"
    backup_root.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(target), str(backup_root))
    return backup_root


def install_skill(paths: Paths, component: Component, *, dry_run: bool = False) -> SkillPlan:
    plan = plan_skill(paths, component)
    if dry_run or plan.action == "noop":
        return plan

    source = store_path(paths, component.digest or "")
    target = plan.target
    target.parent.mkdir(parents=True, exist_ok=True)

    temp = target.parent / f".tmp-{plan.host_id}-{os.getpid()}"
    shutil.rmtree(temp, ignore_errors=True)
    shutil.copytree(source, temp, copy_function=shutil.copy2)
    fsync_dir(target.parent)

    if target.exists():
        _backup(paths, target, plan.host_id)
    os.replace(temp, target)

    inventory = load_inventory(paths).without_component(component.id)
    now = utcnow()
    for relative in plan.files:
        generated = target / relative
        inventory.entries.append(
            InventoryEntry(
                path=str(generated),
                kind="skill",
                component_id=component.id,
                host_id=plan.host_id,
                content_sha256=_file_sha256(generated),
                source_digest=component.digest or "",
                profile=PROFILE_DEFAULT,
                generated_at=now,
            )
        )
    _save_inventory(paths, inventory)
    return plan


def inspect(paths: Paths) -> list[dict[str, str]]:
    """Compare the inventory against the filesystem; return drift rows."""
    report: list[dict[str, str]] = []
    for entry in load_inventory(paths).entries:
        path = Path(entry.path)
        if not path.is_file():
            report.append({"path": entry.path, "state": "missing", "component": entry.component_id})
        elif _file_sha256(path) != entry.content_sha256:
            report.append(
                {"path": entry.path, "state": "modified", "component": entry.component_id}
            )
        else:
            report.append({"path": entry.path, "state": "ok", "component": entry.component_id})
    return report
