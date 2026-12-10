"""Lockfile handling for GAARA (docs/SPEC.md §9).

``gaara.lock`` is a canonical JSON snapshot of what a project has installed: the
per-profile component set with its audit provenance, the assignments, and the host
adapter generation. It is per project (``<root>/gaara.lock``) and machine-readable so
``doctor``/CI can diff the desired state against the store.
"""

from __future__ import annotations

import json
from pathlib import Path

from gaara import profiles, registry, resolver
from gaara.adapters import opencode
from gaara.fsutil import atomic_write_text
from gaara.paths import Paths
from gaara.timeutil import utcnow

SCHEMA_VERSION = 1
LOCKFILE_NAME = "gaara.lock"
HOST_VERSION = "2.2.0"  # docs/OPENCODE_SPIKE.md §1


def _kind_of(desired: object, component_id: str) -> str:
    for skill in desired.skills:  # type: ignore[attr-defined]
        if skill.component_id == component_id:
            return "skill"
    return "agent"


def _digest_of(desired: object, component_id: str) -> str | None:
    for item in (*desired.skills, *desired.agents):  # type: ignore[attr-defined]
        if item.component_id == component_id:
            return item.digest
    return None


def build(paths: Paths, *, profile: str, desired: object) -> dict:
    """Assemble the lockfile payload for ``profile`` from the desired state."""
    records = {record.id: record for record in registry.list_components(paths)}
    ids = sorted(
        {
            *(skill.component_id for skill in desired.skills),  # type: ignore[attr-defined]
            *(agent.component_id for agent in desired.agents),  # type: ignore[attr-defined]
        }
    )

    components: list[dict] = []
    for component_id in ids:
        record = records.get(component_id)
        components.append(
            {
                "id": component_id,
                "kind": record.kind if record is not None else _kind_of(desired, component_id),
                "version": None,
                "origin": record.origin if record is not None else component_id.split("/", 1)[0],
                "provenance": record.provenance if record is not None else "unknown",
                "digest": record.digest
                if record is not None
                else _digest_of(desired, component_id),
                "audit": {
                    "status": record.audit_status if record is not None else "not_audited",
                    "scanner_version": record.scanner_version if record is not None else None,
                    "ruleset_version": record.ruleset_version if record is not None else None,
                },
            }
        )

    try:
        assignments = {
            agent_id: list(skills)
            for agent_id, skills in resolver.resolve(paths, profile=profile).assignments.items()
        }
    except (resolver.ResolveError, profiles.ProfileError):
        assignments = {}

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": utcnow(),
        "profile": profile,
        "components": components,
        "assignments": assignments,
        "host": {
            "adapter": "opencode",
            "adapter_version": opencode.ADAPTER_VERSION,
            "host_version": HOST_VERSION,
        },
    }


def write(project_root: Path | str, lock: dict) -> Path:
    """Write ``lock`` canonically to ``<project_root>/gaara.lock`` (atomic)."""
    # Atomic replace only. The CLI serializes host mutations under ``host.lock`` and
    # calls this inside that critical section, so no separate lockfile lock
    # (docs/SPEC.md §12) is taken here.
    path = Path(project_root).expanduser() / LOCKFILE_NAME
    text = json.dumps(lock, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_text(path, text)
    return path


def read(project_root: Path | str) -> dict | None:
    """Return the parsed lockfile, or ``None`` when absent."""
    path = Path(project_root).expanduser() / LOCKFILE_NAME
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))
