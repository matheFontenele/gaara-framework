"""OpenCode v2 adapter (Phase 5, docs/SPEC.md §10/§14, docs/OPENCODE_SPIKE.md §6).

Materializes a resolved :class:`~gaara.adapters.base.DesiredState` into the host:

* skills → ``<opencode config>/skills/<host_id>/`` (byte-copy of the approved snapshot,
  executable bit preserved);
* agents → ``<opencode config>/agents/<host_id>.md`` (generated, with a GAARA marker).

The adapter never edits the user's ``opencode.json``, ``db`` or ``repos/`` and never
reads the live drop-in source: every byte comes from the immutable store snapshot.

Skills cannot carry a marker (YAML frontmatter must be the first bytes of ``SKILL.md``),
so the managed inventory is authoritative for them. That is a documented limitation.

:func:`plan` also reconciles the host: a GAARA-managed artifact whose ``component_id`` is
no longer desired is planned as ``remove`` (a drifted one is a fatal ``conflict``), so a
plain ``install`` after ``disable`` cleans up the materialized file.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from gaara.adapters.base import (
    DesiredAgent,
    DesiredSkill,
    DesiredState,
    Drift,
    Plan,
    PlannedOp,
)
from gaara.fsutil import atomic_write_bytes, fsync_dir, replace_path
from gaara.hashing import TreeHashError, digest_directory
from gaara.paths import Paths, opencode_config_dir
from gaara.store import SnapshotError, revalidate, store_path
from gaara.timeutil import utcnow

if TYPE_CHECKING:
    from collections.abc import Sequence

ADAPTER_VERSION = "0.2.0"
PROFILE_DEFAULT = "default"

# Generated agent files carry this comment line inside the frontmatter; it is the only
# in-file proof that GAARA manages the target (skills cannot carry a marker — YAML
# frontmatter must be the first bytes of ``SKILL.md``). The exact string is frozen: the
# host-reconcile removals in :func:`_plan_removals` match on it.
_MANAGED_MARKER_PREFIX = "# gaara:managed component="

# ``agent.yaml`` permission action → opencode ``permissions`` host action(s)
# (docs/SPEC.md §6.1, docs/OPENCODE_SPIKE.md §4.2). ``write`` becomes ``edit``; ``network``
# is the only action that fans out (both host actions carry the same declared effect);
# ``mcp`` has no host action, so a declared ``mcp`` is a documented no-op — we emit no
# rule and the host default applies.
_PERMISSION_HOST_ACTIONS: dict[str, tuple[str, ...]] = {
    "read": ("read",),
    "write": ("edit",),
    "shell": ("shell",),
    "subagent": ("subagent",),
    "network": ("webfetch", "websearch"),
    "mcp": (),
}

# Pinned emission order for the host rules. Different actions never overlap on
# ``resource: "*"``, so cross-action order is cosmetic — but it is frozen for the
# byte-level contract. The ``skill`` block (most specific) is always emitted LAST.
_PERMISSION_EMIT_ORDER = ("read", "edit", "shell", "subagent", "webfetch", "websearch")

# Pattern-scoped rules, verified against opencode v2.6.6: permission ``resource`` is an
# anchored glob (``*``/``?``; ``*`` also crosses ``/``) and the last matching rule wins.
# Emitted after the action's wildcard rule; keyed by component id so local agents keep
# the action-level behavior.
_SCOPED_EDIT_ALLOW: dict[str, tuple[str, ...]] = {
    "builtin/tester": ("tests/*", "*/tests/*"),
    "builtin/docs-writer": ("docs/*", "*/docs/*"),
}
_SCOPED_SHELL_RULES: dict[str, tuple[tuple[str, str], ...]] = {
    "builtin/git-manager": (
        ("git status*", "allow"),
        ("git diff*", "allow"),
        ("git commit*", "ask"),
        ("git push*", "deny"),
        ("*--force*", "deny"),
    ),
}

__all__ = [
    "ADAPTER_VERSION",
    "AdapterError",
    "Drift",
    "Inventory",
    "InventoryEntry",
    "Plan",
    "PlannedOp",
    "apply",
    "host_id_for",
    "inspect",
    "load_inventory",
    "plan",
    "resolve_skill_host_ids",
    "uninstall",
]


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
    generation_id: str = ""
    generated_at: str = ""
    profile: str = PROFILE_DEFAULT
    entries: list[InventoryEntry] = field(default_factory=list)

    def for_component(self, component_id: str) -> list[InventoryEntry]:
        return [entry for entry in self.entries if entry.component_id == component_id]

    def managed_host_id(self, host_id: str) -> bool:
        return any(entry.host_id == host_id for entry in self.entries)


def host_id_for(component_id: str, kind: str) -> str:
    """Deterministic GAARA-id → host-id mapping (docs/SPEC.md §2.3, OPENCODE_SPIKE §6.3).

    For skills this is the *preferred* id (``<slug>``); :func:`plan` applies the
    collision fallback to ``gaara-local-<slug>`` when the preferred target is taken
    by content GAARA does not manage.
    """
    origin, _, slug = component_id.partition("/")
    if kind == "agent":
        return f"gaara-local-{slug}" if origin == "local" else f"gaara-{slug}"
    return slug


def _inventory_path(paths: Paths) -> Path:
    return paths.host_dir / "inventory.json"


def _skills_root() -> Path:
    return opencode_config_dir() / "skills"


def _agents_root() -> Path:
    return opencode_config_dir() / "agents"


def _root_for(kind: str, host_id: str) -> Path:
    if kind == "skill":
        return _skills_root() / host_id
    return _agents_root() / f"{host_id}.md"


def _file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            hasher.update(chunk)
    return hasher.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_inventory(paths: Paths) -> Inventory:
    path = _inventory_path(paths)
    if not path.is_file():
        return Inventory()
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = [InventoryEntry(**entry) for entry in payload.get("entries", [])]
    return Inventory(
        schema_version=payload.get("schema_version", 1),
        adapter_version=payload.get("adapter_version", ADAPTER_VERSION),
        generation_id=payload.get("generation_id", ""),
        generated_at=payload.get("generated_at", ""),
        profile=payload.get("profile", PROFILE_DEFAULT),
        entries=entries,
    )


def _save_inventory(paths: Paths, inventory: Inventory) -> None:
    payload = {
        "schema_version": inventory.schema_version,
        "adapter_version": inventory.adapter_version,
        "generation_id": inventory.generation_id,
        "generated_at": inventory.generated_at or utcnow(),
        "profile": inventory.profile,
        "entries": [asdict(entry) for entry in inventory.entries],
    }
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    atomic_write_bytes(_inventory_path(paths), text.encode())


# --- planning ---------------------------------------------------------------


def _managed_by(inventory: Inventory, host_id: str, component_id: str) -> bool:
    """True only when ``host_id`` is managed by *this* component (not a namesake)."""
    return any(
        entry.host_id == host_id and entry.component_id == component_id
        for entry in inventory.entries
    )


def _resolve_skill_host_id(inventory: Inventory, skill: DesiredSkill) -> str:
    """Apply the local-skill collision fallback (§6.3); builtin ids never fall back.

    The preferred ``<slug>`` is reused only when it is managed by the *same*
    component. A target managed by a different component (e.g. ``builtin/foo`` vs
    ``local/foo``) counts as taken, so ``local`` falls back and ``builtin`` conflicts.
    """
    origin, _, slug = skill.component_id.partition("/")
    preferred = host_id_for(skill.component_id, "skill")
    if origin != "local":
        return skill.host_id
    if skill.host_id != preferred:
        return skill.host_id
    if _managed_by(inventory, preferred, skill.component_id):
        return preferred
    if not (_skills_root() / preferred).exists():
        return preferred
    return f"gaara-local-{slug}"


def resolve_skill_host_ids(paths: Paths, skills: Sequence[DesiredSkill]) -> dict[str, str]:
    """Map each ``DesiredSkill.component_id`` to its ACTUAL host id (fallback applied).

    Uses the exact same resolution as :func:`plan`, so callers (the CLI) can build a
    :class:`DesiredState` whose ``host_id`` already matches what will be installed.
    """
    inventory = load_inventory(paths)
    return {skill.component_id: _resolve_skill_host_id(inventory, skill) for skill in skills}


def _permission_effects(declared: dict[str, str], capabilities: tuple[str, ...]) -> dict[str, str]:
    """Declared ``agent.yaml`` permissions → host actions, deriving ``edit`` from ``write``.

    When the manifest declares no ``write`` permission, the ``edit`` rule is derived from
    the declared ``capabilities``: ``write`` present → ``allow``, absent → ``deny``. This
    keeps a declared capability honest — an agent without ``write`` never inherits the
    host's implicit ``edit: allow``. An explicit ``write`` permission always wins.
    """
    host_effects: dict[str, str] = {}
    for action, effect in declared.items():
        for host_action in _PERMISSION_HOST_ACTIONS.get(action, ()):
            host_effects[host_action] = effect
    if "write" not in declared:
        host_effects["edit"] = "allow" if "write" in capabilities else "deny"
    return host_effects


def _agent_artifact(paths: Paths, agent: DesiredAgent) -> bytes:
    """Render the agent document (SPEC §14); prompt body is verbatim from the store.

    The marker is a YAML comment *inside* the frontmatter. A comment before the
    opening ``---`` does not parse as frontmatter on opencode v2.2.0: ``mode`` falls
    back to ``primary``, ``description`` is lost, the ``skill`` deny*allow block leaks
    into the system prompt (empirical, ``opencode debug agents``).

    Network deny goes through ``permissions:`` entries too: the singular
    ``permission:`` key is unsupported and silently dropped by opencode v2.2.0
    (``ignored unsupported agent fields fields=["permission"]``).

    Declared ``agent.yaml`` permissions (``read``/``write``/``shell``/``subagent``/
    ``network``) are enforced as host ``permissions`` rules via
    :data:`_PERMISSION_HOST_ACTIONS`; an action that is not declared emits no rule, so the
    host default applies — except ``edit``, which is always emitted when ``write`` is
    undeclared (derived from ``capabilities``; see :func:`_permission_effects`).
    ``skill`` rules are emitted last (most specific). Builtin agents with scoped rules
    (:data:`_SCOPED_EDIT_ALLOW`, :data:`_SCOPED_SHELL_RULES`) emit them right after the
    action's wildcard rule; a scoped ``edit`` narrows its wildcard to ``deny``.

    A declared delegation scope (``agent.subagent_allowlist``) replaces the ``subagent``
    wildcard rule with ``resource: "*" effect: deny`` followed by one ``allow`` per host
    id, in order: last matching rule wins on opencode v2.2.0, so this is the allowlist
    idiom (verified against ``opencode debug agents``). ``skill`` stays last.

    The legacy ``tools:`` field is also dropped by opencode v2.2.0 (``ignored
    unsupported agent fields fields=["tools"]``); network allow/deny rides on the
    ``permissions:`` entries below, so no ``tools:`` block is emitted.
    """
    snapshot = store_path(paths, agent.digest)
    prompt_path = Path(agent.prompt_path)
    if prompt_path.is_absolute():
        raise AdapterError("invalid_prompt_path", f"absolute prompt path: {agent.prompt_path}")
    root = snapshot.resolve()
    body_path = (snapshot / prompt_path).resolve()
    if not body_path.is_relative_to(root):
        raise AdapterError(
            "invalid_prompt_path", f"prompt path escapes snapshot: {agent.prompt_path}"
        )
    body = body_path.read_bytes()
    lines = [
        "---",
        f"{_MANAGED_MARKER_PREFIX}{agent.component_id} source={agent.digest}",
        f"description: {json.dumps(agent.description)}",
        f"mode: {agent.mode}",
    ]
    if agent.model:
        lines.append(f"model: {agent.model}")
    lines.append("permissions:")
    # Declared permissions → ordered host rules. Expand each declared action to its host
    # actions (keeping the declared effect) and derive ``edit`` from ``write``, then emit in
    # the pinned order so the output is deterministic regardless of the dict ordering.
    host_effects = _permission_effects(agent.permissions, agent.capabilities)
    scoped_edit = _SCOPED_EDIT_ALLOW.get(agent.component_id)
    scoped_shell = _SCOPED_SHELL_RULES.get(agent.component_id, ())
    for host_action in _PERMISSION_EMIT_ORDER:
        if host_action in host_effects and not (
            host_action == "subagent" and agent.subagent_allowlist is not None
        ):
            effect = host_effects[host_action]
            if host_action == "edit" and scoped_edit:
                effect = "deny"
            lines += [
                f"  - action: {host_action}",
                '    resource: "*"',
                f"    effect: {effect}",
            ]
        if host_action == "edit" and scoped_edit:
            for pattern in scoped_edit:
                lines += [
                    "  - action: edit",
                    f"    resource: {json.dumps(pattern)}",
                    "    effect: allow",
                ]
        if host_action == "shell":
            for pattern, effect in scoped_shell:
                lines += [
                    "  - action: shell",
                    f"    resource: {json.dumps(pattern)}",
                    f"    effect: {effect}",
                ]
    if agent.subagent_allowlist is not None:
        lines += [
            "  - action: subagent",
            '    resource: "*"',
            "    effect: deny",
        ]
        for host_id in agent.subagent_allowlist:
            lines += [
                "  - action: subagent",
                f'    resource: "{host_id}"',
                "    effect: allow",
            ]
    lines += [
        "  - action: skill",
        '    resource: "*"',
        "    effect: deny",
    ]
    for allowed in agent.allowed_skill_host_ids:
        lines.append("  - action: skill")
        lines.append(f'    resource: "{allowed}"')
        lines.append("    effect: allow")
    lines.append("---")
    return ("\n".join(lines) + "\n").encode() + body


def _plan_skill(paths: Paths, inventory: Inventory, skill: DesiredSkill) -> PlannedOp:
    try:
        revalidate(paths, skill.digest)
    except SnapshotError as error:
        raise AdapterError(error.code, str(error)) from error
    host_id = _resolve_skill_host_id(inventory, skill)
    target = _skills_root() / host_id
    if not target.exists():
        action, reason = "create", ""
    elif not _managed_by(inventory, host_id, skill.component_id):
        action, reason = "conflict", "unmanaged target"
    else:
        try:
            current = digest_directory(target)
        except TreeHashError as error:
            raise AdapterError("unmanaged_target", str(error)) from error
        except OSError as error:
            raise AdapterError("target_unreadable", str(error)) from error
        if current == skill.digest:
            action, reason = "noop", ""
        else:
            # Update is silent today; flag a local host edit so `install` never erases it
            # without warning. Recorded source digest == what we wrote at the last install.
            entries = inventory.for_component(skill.component_id)
            recorded = entries[0].source_digest if entries else None
            action = "update"
            reason = (
                "overwrites local modification"
                if recorded is not None and current != recorded
                else ""
            )
    return PlannedOp(
        action=action,
        kind="skill",
        component_id=skill.component_id,
        host_id=host_id,
        path=str(target),
        reason=reason,
    )


def _plan_agent(paths: Paths, inventory: Inventory, agent: DesiredAgent) -> PlannedOp:
    try:
        revalidate(paths, agent.digest)
    except SnapshotError as error:
        raise AdapterError(error.code, str(error)) from error
    target = _agents_root() / f"{agent.host_id}.md"
    desired_sha = _sha256_bytes(_agent_artifact(paths, agent))
    if not target.exists():
        action, reason = "create", ""
    elif not _managed_by(inventory, agent.host_id, agent.component_id):
        action, reason = "conflict", "unmanaged target"
    elif target.is_file() and _file_sha256(target) == desired_sha:
        action, reason = "noop", ""
    else:
        # Flag a local host edit instead of silently overwriting it on install.
        entries = inventory.for_component(agent.component_id)
        recorded = entries[0].content_sha256 if entries else None
        action = "update"
        reason = (
            "overwrites local modification"
            if target.is_file() and recorded is not None and _file_sha256(target) != recorded
            else ""
        )
    return PlannedOp(
        action=action,
        kind="agent",
        component_id=agent.component_id,
        host_id=agent.host_id,
        path=str(target),
        reason=reason,
    )


def _plan_removals(inventory: Inventory, desired: DesiredState) -> list[PlannedOp]:
    """Reconcile the host: plan removal of managed artifacts no longer in ``desired``.

    A managed artifact is stale when its ``component_id`` is absent from ``desired``. It
    is removed only when its bytes still match the inventory; a drifted file is a fatal
    ``conflict`` so :func:`apply` aborts before touching anything (fail closed). Agent
    targets require the GAARA marker for this component — an unmarked (or differently
    owned) agent file is never deleted. A managed file already missing on disk still
    emits ``remove`` so ``apply`` drops the stale inventory entry.
    """
    desired_ids = {skill.component_id for skill in desired.skills} | {
        agent.component_id for agent in desired.agents
    }
    ops: list[PlannedOp] = []
    for entry in inventory.entries:
        if entry.component_id in desired_ids:
            continue
        path = Path(entry.path)
        if not path.is_file():
            action, reason = "remove", ""
        elif entry.kind == "agent":
            data = path.read_bytes()
            marker = f"{_MANAGED_MARKER_PREFIX}{entry.component_id} ".encode()
            if marker not in data:
                action, reason = "conflict", "unmanaged target"
            elif _sha256_bytes(data) == entry.content_sha256:
                action, reason = "remove", ""
            else:
                action, reason = "conflict", "modified since install"
        else:  # skill: the inventory is the only ownership proof (no marker)
            if _file_sha256(path) == entry.content_sha256:
                action, reason = "remove", ""
            else:
                action, reason = "conflict", "modified since install"
        ops.append(
            PlannedOp(
                action=action,
                kind=entry.kind,
                component_id=entry.component_id,
                host_id=entry.host_id,
                path=entry.path,
                reason=reason,
            )
        )
    return ops


def plan(paths: Paths, desired: DesiredState) -> Plan:
    """Compute the host changes for ``desired`` (pure: reads the store, writes nothing).

    Plans the desired components, then reconciles: managed artifacts whose
    ``component_id`` is no longer desired are planned for removal (:func:`_plan_removals`).
    """
    inventory = load_inventory(paths)
    ops = [_plan_skill(paths, inventory, skill) for skill in desired.skills]
    ops.extend(_plan_agent(paths, inventory, agent) for agent in desired.agents)
    ops.extend(_plan_removals(inventory, desired))
    ops.sort(key=lambda op: (op.kind, op.host_id, op.path))
    return Plan(ops=tuple(ops))


# --- applying ---------------------------------------------------------------


def _backup(paths: Paths, target: Path, host_id: str) -> Path:
    stamp = utcnow().replace(":", "").replace("-", "")
    backup_root = paths.host_dir / "backups" / f"{stamp}-{host_id}"
    backup_root.parent.mkdir(parents=True, exist_ok=True)
    if backup_root.exists():
        shutil.rmtree(backup_root, ignore_errors=True)
    shutil.move(str(target), str(backup_root))
    return backup_root


def _write_skill(paths: Paths, inventory: Inventory, skill: DesiredSkill, op: PlannedOp) -> None:
    source = store_path(paths, skill.digest)
    target = Path(op.path)
    target.parent.mkdir(parents=True, exist_ok=True)

    temp = target.parent / f".tmp-{op.host_id}-{os.getpid()}"
    shutil.rmtree(temp, ignore_errors=True)
    shutil.copytree(source, temp, copy_function=shutil.copy2)
    fsync_dir(target.parent)

    if target.exists():
        _backup(paths, target, op.host_id)
    replace_path(temp, target)

    now = utcnow()
    inventory.entries = [e for e in inventory.entries if e.component_id != skill.component_id]
    for generated in sorted(p for p in target.rglob("*") if p.is_file()):
        inventory.entries.append(
            InventoryEntry(
                path=str(generated),
                kind="skill",
                component_id=skill.component_id,
                host_id=op.host_id,
                content_sha256=_file_sha256(generated),
                source_digest=skill.digest,
                profile=inventory.profile,
                generated_at=now,
            )
        )


def _write_agent(paths: Paths, inventory: Inventory, agent: DesiredAgent, op: PlannedOp) -> None:
    artifact = _agent_artifact(paths, agent)
    target = Path(op.path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        _backup(paths, target, op.host_id)
    atomic_write_bytes(target, artifact)

    inventory.entries = [e for e in inventory.entries if e.component_id != agent.component_id]
    inventory.entries.append(
        InventoryEntry(
            path=str(target),
            kind="agent",
            component_id=agent.component_id,
            host_id=op.host_id,
            content_sha256=_sha256_bytes(artifact),
            source_digest=agent.digest,
            profile=inventory.profile,
            generated_at=utcnow(),
        )
    )


def _apply_removal(inventory: Inventory, op: PlannedOp) -> None:
    """Unlink a stale managed file and drop its inventory entry (reconcile removal).

    Refuses (fails closed) any target outside the managed root for ``op`` so a
    tampered/odd inventory entry can never unlink a file outside GAARA's tree.
    """
    root = _root_for(op.kind, op.host_id)
    if not Path(op.path).resolve().is_relative_to(root.resolve()):
        raise AdapterError(
            "unmanaged_target", f"{op.path} outside managed root {root}; refusing remove"
        )
    Path(op.path).unlink(missing_ok=True)
    inventory.entries = [entry for entry in inventory.entries if entry.path != op.path]
    stop = _skills_root() if op.kind == "skill" else _agents_root()
    _prune_empty(_root_for(op.kind, op.host_id), stop)


def apply(paths: Paths, plan: Plan, desired: DesiredState) -> Plan:
    """Execute ``plan`` idempotently. Fails closed on any unmanaged-target conflict."""
    conflicts = [op for op in plan.ops if op.action == "conflict"]
    if conflicts:
        first = conflicts[0]
        raise AdapterError(
            "unmanaged_target",
            f"{first.path} exists and is not managed by GAARA; refusing to overwrite",
        )

    skills = {skill.component_id: skill for skill in desired.skills}
    agents = {agent.component_id: agent for agent in desired.agents}
    inventory = load_inventory(paths)

    changed = False
    for op in plan.ops:
        if op.action == "noop":
            continue
        changed = True
        if op.action == "remove":
            _apply_removal(inventory, op)
        elif op.kind == "skill":
            _write_skill(paths, inventory, skills[op.component_id], op)
        else:
            _write_agent(paths, inventory, agents[op.component_id], op)

    if changed:
        inventory.adapter_version = ADAPTER_VERSION
        inventory.generation_id = str(uuid.uuid4())
        inventory.generated_at = utcnow()
        inventory.profile = desired.profile
        _save_inventory(paths, inventory)
    return plan


# --- uninstalling -----------------------------------------------------------


def _prune_empty(start: Path, stop: Path) -> None:
    """Remove empty directories left by an uninstall.

    Walks ``start`` bottom-up so nested empty subdirectories are pruned before their
    parents, then walks the parent chain up to (never including) ``stop``. A directory
    that still holds files (drift was preserved) is left untouched, stopping the chain.
    """
    if start.is_dir():
        for dirpath, _dirnames, _filenames in os.walk(start, topdown=False):
            with contextlib.suppress(OSError):
                Path(dirpath).rmdir()
    current = start
    while current != stop and current.parent != current:
        parent = current.parent
        if current.is_dir():
            try:
                current.rmdir()
            except OSError:
                break
        current = parent


def uninstall(paths: Paths, component_ids: Sequence[str] | None = None) -> list[PlannedOp]:
    """Remove GAARA-managed files whose bytes still match the inventory.

    Drifted files are preserved and reported with ``reason="drift"``. Shared
    ``skills``/``agents`` directories are never removed.
    """
    inventory = load_inventory(paths)
    wanted = set(component_ids) if component_ids is not None else None

    ops: list[PlannedOp] = []
    kept: list[InventoryEntry] = []
    removed_roots: set[tuple[str, str]] = set()
    for entry in inventory.entries:
        if wanted is not None and entry.component_id not in wanted:
            kept.append(entry)
            continue
        path = Path(entry.path)
        if path.is_file() and _file_sha256(path) == entry.content_sha256:
            path.unlink()
            removed_roots.add((entry.kind, entry.host_id))
            ops.append(
                PlannedOp(
                    action="remove",
                    kind=entry.kind,
                    component_id=entry.component_id,
                    host_id=entry.host_id,
                    path=entry.path,
                )
            )
        else:
            kept.append(entry)
            ops.append(
                PlannedOp(
                    action="preserve",
                    kind=entry.kind,
                    component_id=entry.component_id,
                    host_id=entry.host_id,
                    path=entry.path,
                    reason="drift",
                )
            )

    for kind, host_id in removed_roots:
        stop = _skills_root() if kind == "skill" else _agents_root()
        _prune_empty(_root_for(kind, host_id), stop)

    inventory.entries = kept
    _save_inventory(paths, inventory)
    ops.sort(key=lambda op: (op.kind, op.host_id, op.path))
    return ops


# --- inspecting -------------------------------------------------------------


def inspect(paths: Paths) -> list[Drift]:
    """Compare the managed inventory against the filesystem.

    States: ``ok`` / ``missing`` / ``modified`` per managed file, ``orphan`` when a
    managed component root vanished, ``unmanaged`` when a managed skill dir now holds
    files that are not in the inventory. Sorted by ``(component_id, kind, path)``.
    """
    inventory = load_inventory(paths)
    groups: dict[tuple[str, str, str], list[InventoryEntry]] = {}
    for entry in inventory.entries:
        groups.setdefault((entry.component_id, entry.kind, entry.host_id), []).append(entry)

    drifts: list[Drift] = []
    for (component_id, kind, host_id), entries in groups.items():
        root = _root_for(kind, host_id)
        if not root.exists():
            drifts.append(
                Drift(component_id=component_id, kind=kind, path=str(root), state="orphan")
            )
            continue
        tracked = {entry.path for entry in entries}
        for entry in entries:
            path = Path(entry.path)
            if not path.is_file():
                state = "missing"
            elif _file_sha256(path) == entry.content_sha256:
                state = "ok"
            else:
                state = "modified"
            drifts.append(Drift(component_id=component_id, kind=kind, path=entry.path, state=state))
        if (
            kind == "skill"
            and root.is_dir()
            and any(
                p.is_file()
                and str(p) not in tracked
                and "__pycache__" not in p.parts
                and p.suffix not in {".pyc", ".pyo"}
                for p in root.rglob("*")
            )
        ):
            drifts.append(
                Drift(component_id=component_id, kind=kind, path=str(root), state="unmanaged")
            )

    drifts.sort(key=lambda drift: (drift.component_id, drift.kind, drift.path))
    return drifts
