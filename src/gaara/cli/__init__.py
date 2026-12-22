"""GAARA CLI — Phase 0C/1/2 surface.

Commands: ``skill``, ``agent``, ``project``, ``profile``, ``install`` and ``doctor``.
Exit codes follow docs/ARCHITECTURE.md §6.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from typing import NoReturn

import typer
import yaml
from pydantic import ValidationError
from rich.console import Console
from rich.table import Table

from gaara import (
    builtin,
    context_report,
    discovery,
    hostplugin,
    hostprobe,
    lockfile,
    manifest,
    profiles,
    registry,
    resolver,
    security,
    trust,
    usage,
)
from gaara.adapters import opencode
from gaara.adapters.base import DesiredAgent, DesiredSkill, DesiredState
from gaara.fsutil import atomic_write_text, file_lock
from gaara.manifest import ManifestError
from gaara.models import MODEL_PATTERN, Kind
from gaara.paths import Paths, opencode_config_dir
from gaara.registry import Component
from gaara.security import baseline
from gaara.store import SnapshotError, revalidate, snapshot, store_path

app = typer.Typer(
    help=(
        "GAARA Framework — local-first agent & skill manager "
        "(Linux, macOS, Windows; OpenCode-first)."
    ),
    no_args_is_help=True,
)
skill_app = typer.Typer(help="Discover, snapshot, audit and enable skills.", no_args_is_help=True)
agent_app = typer.Typer(help="Discover, import and enable local agents.", no_args_is_help=True)
project_app = typer.Typer(
    help="Explicit project trust for .gaara/ directories.", no_args_is_help=True
)
profile_app = typer.Typer(
    help="Inspect and validate effective profiles (global → project).", no_args_is_help=True
)
team_app = typer.Typer(
    help="List, inspect and copy shipped team presets into global profiles.",
    no_args_is_help=True,
)
plugin_app = typer.Typer(
    help="Install the GAARA OpenCode panel plugin (opt-in; edits host config).",
    no_args_is_help=True,
)
skills_app = typer.Typer(
    help="Assign or remove skills for one agent (agent-centric).", no_args_is_help=True
)
model_app = typer.Typer(
    help="Set or reset the model override for an agent (profile-level).", no_args_is_help=True
)
app.add_typer(skill_app, name="skill")
app.add_typer(agent_app, name="agent")
agent_app.add_typer(skills_app, name="skills")
agent_app.add_typer(model_app, name="model")
app.add_typer(project_app, name="project")
app.add_typer(profile_app, name="profile")
app.add_typer(team_app, name="team")
app.add_typer(plugin_app, name="plugin")

console = Console()

EXIT_USAGE = 1
EXIT_VALIDATION = 2
EXIT_SECURITY = 3
EXIT_INTEGRITY = 4
EXIT_CONFLICT = 5

# Mirror of the audit gate (registry.Component.activatable) plus carried-forward
# approvals: only these may be materialized into a host (docs/SPEC.md §11).
_ACTIVATABLE = {
    "audited_no_findings",
    "audited_with_findings",
    "approved_by_user",
    "approval_carried_forward",
}

_CONFIDENTIALITY_NOTE = (
    "[dim]skill scoping controls exposure/attention and structured loading, not "
    "confidentiality: an agent with broad read can still read other SKILL.md files[/dim]"
)

# Shipped preset ``init --starter`` provisions and activates (docs/SPEC.md §8).
INITIAL_PROFILE = "basic-team"
# Shipped legacy profile: kept for old installs and ``profile refresh starter``.
LEGACY_PROFILE = "starter"


def _paths() -> Paths:
    paths = Paths.resolve()
    paths.ensure()
    return paths


def _project_root(value: str | None) -> Path | None:
    if value is None:
        return None
    return Path(value).expanduser().resolve()


def _short(digest: str | None) -> str:
    if not digest:
        return "-"
    return digest.removeprefix("sha256:")[:12]


_AUDIT_LABELS = {
    "not_audited": "-",
    "audited_no_findings": "clean",
    "audited_with_findings": "findings",
    "approved_by_user": "approved",
    "blocked": "blocked",
    "modified_since_audit": "stale",
}


def _audit_label(status: str) -> str:
    return _AUDIT_LABELS.get(status, status)


# Worst-first: a component's ``estado`` is the worst of its managed file states.
_DRIFT_STATE_ORDER = ("ok", "unmanaged", "modified", "missing", "orphan")

# PT labels for every state ``doctor`` can show (drift rows + snapshot integrity).
_STATE_LABELS = {
    "ok": "ok",
    "missing": "faltando",
    "modified": "modificado",
    "orphan": "órfão",
    "unmanaged": "não-gerenciado",
    "store_missing": "faltando",
    "store_corrupt": "corrompido",
}


def _state_label(state: str) -> str:
    return _STATE_LABELS.get(state, state)


def _tilde_path(path: Path) -> str:
    """``path`` relative to the home directory when possible (``~/…``)."""
    try:
        return f"~/{path.relative_to(Path.home()).as_posix()}"
    except ValueError:
        return str(path)


def _host_path(path: Path) -> str:
    """``path`` relative to the host config dir when possible (compact drill-down)."""
    try:
        return path.relative_to(opencode_config_dir()).as_posix()
    except ValueError:
        return _tilde_path(path)


# Health-score deductions (deterministic). Each signal below subtracts its weight
# once per distinct occurrence; the score is ``max(0, 100 - Σ)``. Documented so a
# reviewer can reason about the number without reading the aggregation code.
_DOCTOR_WEIGHTS = {
    "snapshot_corrupt": 25,  # snapshot missing/corrupt in the store
    "host_orphan": 10,  # managed host component root vanished
    "host_unmanaged": 10,  # managed skill dir holds untracked files
    "host_modified": 10,  # managed file content drifted from the inventory
    "host_missing": 10,  # managed file no longer present
    "host_v1": 15,  # host is the v1 line: per-agent permissions are not enforced
    "enabled_not_snapshotted": 10,  # enabled in profile but never snapshotted
    "profile_divergent": 5,  # global profile differs from the shipped pack
    "enabled_not_hosted": 5,  # enabled+snapshotted but absent from the host
    "hosted_not_enabled": 5,  # in host but not enabled in profile (inverse of enabled_not_hosted)
}

# Drift component state → weight key (``ok`` deducts nothing).
_DRIFT_WEIGHT_KEY = {
    "orphan": "host_orphan",
    "unmanaged": "host_unmanaged",
    "modified": "host_modified",
    "missing": "host_missing",
}


def _health_score(deduction: int) -> int:
    return max(0, 100 - deduction)


def _health_band(score: int) -> str:
    if score >= 90:
        return "saudável"
    if score >= 70:
        return "atenção"
    return "crítico"


def _aggregate_drift(paths: Paths, drift: list[opencode.Drift]) -> list[dict]:
    """Collapse per-file drift rows into one row per component (worst state wins)."""
    inventory = opencode.load_inventory(paths)
    grouped: dict[str, list[opencode.Drift]] = {}
    for row in drift:
        grouped.setdefault(row.component_id, []).append(row)

    aggregated: list[dict] = []
    for component_id, rows in grouped.items():
        kind = rows[0].kind
        state = max((row.state for row in rows), key=_DRIFT_STATE_ORDER.index)
        entries = inventory.for_component(component_id)
        if entries and kind == "skill":
            root = opencode_config_dir() / "skills" / entries[0].host_id
        elif entries:
            root = opencode_config_dir() / "agents" / f"{entries[0].host_id}.md"
        else:
            root = Path(rows[0].path)
        detail = _tilde_path(root) + ("/" if kind == "skill" else "")
        aggregated.append(
            {
                "component_id": component_id,
                "kind": kind,
                "state": state,
                "files": len(entries),
                "detail": detail,
            }
        )
    return sorted(aggregated, key=lambda item: item["component_id"])


def _print_findings(findings: list[security.Finding]) -> None:
    if not findings:
        console.print("[green]no findings[/green]")
        return
    table = Table(title="Findings", show_lines=False)
    table.add_column("severity")
    table.add_column("rule")
    table.add_column("location")
    table.add_column("evidence", overflow="fold")
    ordered = sorted(
        findings, key=lambda item: security.SEVERITY_ORDER.index(item.severity), reverse=True
    )
    for finding in ordered[:20]:
        colour = {"critical": "red", "high": "red", "medium": "yellow", "low": "cyan"}.get(
            finding.severity, "dim"
        )
        table.add_row(
            f"[{colour}]{finding.severity}[/{colour}]",
            finding.rule_id,
            f"{finding.path}:{finding.line}",
            finding.evidence,
        )
    console.print(table)
    if len(ordered) > 20:
        console.print(f"[dim]… {len(ordered) - 20} more findings[/dim]")


def _print_findings_with_baseline(
    findings: list[security.Finding],
    parts: tuple[list[security.Finding], list[security.Finding]] | None,
    verbose: bool,
) -> None:
    """Quiet the table when a baseline suppresses everything (D5).

    With an active baseline and no NEW findings the known set is noise: print only
    the ``baseline:`` line, unless ``--verbose`` restores the full table. New findings
    always print (never hidden); no baseline → unchanged.
    """
    if parts is not None:
        _known, new_findings = parts
        if new_findings:
            _print_findings(findings if verbose else new_findings)
            return
        if not verbose:
            return
    _print_findings(findings)


def _print_issues(issues: list[discovery.Issue]) -> None:
    for issue in issues:
        console.print(f"[yellow]{issue.code}[/yellow] {issue.path}: {issue.message}")


def _print_diagnostics(diagnostics: list[resolver.Diagnostic]) -> None:
    for diagnostic in diagnostics:
        subject = f" {diagnostic.subject}" if diagnostic.subject else ""
        console.print(f"[yellow]{diagnostic.code}[/yellow]{subject}: {diagnostic.message}")


def _fail_profile(paths: Paths, name: str, error: Exception) -> NoReturn:
    """Map a resolver/profile error to the taxonomy exit codes (ARCHITECTURE §6)."""
    code = getattr(error, "code", "profile_error")
    if code == "profile_not_found":
        available = ", ".join(_profile_names(paths)) or "none"
        console.print(f"[red]profile not found:[/red] {name} (available: {available})")
        raise typer.Exit(EXIT_USAGE)
    console.print(f"[red]{code}[/red]: {error}")
    raise typer.Exit(EXIT_VALIDATION)


def _resolve_effective(
    paths: Paths,
    name: str,
    project_root: Path | None,
    overrides: dict | None = None,
) -> resolver.EffectiveProfile:
    try:
        return resolver.resolve(paths, profile=name, project_root=project_root, overrides=overrides)
    except (resolver.ResolveError, profiles.ProfileError) as error:
        _fail_profile(paths, name, error)


def _profile_names(paths: Paths) -> list[str]:
    return [getattr(name, "name", name) for name in profiles.list_global(paths)]


def _active_name(paths: Paths, override: str | None) -> str:
    """Explicit ``--profile`` wins; otherwise the stored active profile (default)."""
    return override or profiles.get_active(paths)


def _load_editable_profile(paths: Paths, name: str) -> profiles.Profile:
    """Load a global profile for editing; the implicit ``default`` is created on save."""
    try:
        return profiles.load_global(paths, name)
    except profiles.ProfileError as error:
        if error.code == "profile_not_found" and name == profiles.DEFAULT_PROFILE_NAME:
            return profiles.default_profile()
        _fail_profile(paths, name, error)


def _shipped_profile(name: str) -> Path | None:
    """Shipped pack profile ``<packages>/profiles/<name>.yaml`` or ``None`` when absent."""
    root = builtin.package_root()
    if root is None:
        return None
    path = root / "profiles" / f"{name}.yaml"
    return path if path.is_file() else None


def _shipped_presets() -> list[tuple[str, Path]]:
    """Sorted ``(name, path)`` for every shipped team preset profile."""
    root = builtin.package_root()
    if root is None:
        return []
    directory = root / "profiles"
    if not directory.is_dir():
        return []
    return [(path.stem, path) for path in sorted(directory.glob("*.yaml")) if path.is_file()]


def _parse_preset(path: Path) -> profiles.Profile:
    """Parse a shipped preset profile; exit on invalid content."""
    try:
        return profiles.parse_profile(path.read_text(encoding="utf-8"), scope="global", path=path)
    except (profiles.ProfileError, OSError) as error:
        console.print(f"[red]invalid preset[/red] {path}: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error


def _backup_profile(paths: Paths, name: str) -> Path | None:
    """Copy ``<name>.yaml`` to a timestamped sibling; ``None`` when the file is absent."""
    source = profiles.global_profile_path(paths, name)
    if not source.is_file():
        return None
    stamp = registry.utcnow().replace(":", "").replace("-", "")
    backup = source.with_name(f"{source.name}.{stamp}.bak")
    atomic_write_text(backup, source.read_text(encoding="utf-8"))
    return backup


def _profiles_equivalent(left: profiles.Profile, right: profiles.Profile) -> bool:
    """Content equality ignoring serialization/scope/path.

    Compares name, description, host, toggles, assignments, policy and models, so a
    profile that only differs in YAML formatting (e.g. an omitted ``policy:`` block
    that ``save_global`` always emits) is not a divergence.
    """
    return (
        left.name == right.name
        and left.description == right.description
        and left.host == right.host
        and left.agents == right.agents
        and left.skills == right.skills
        and left.assignments == right.assignments
        and left.policy == right.policy
        and left.models == right.models
    )


def _profile_content_matches(target: Path, shipped: Path) -> bool:
    """True when both files parse and are semantically identical; False on any error."""
    try:
        return _profiles_equivalent(
            profiles.parse_profile(target.read_text(encoding="utf-8"), scope="global", path=target),
            profiles.parse_profile(
                shipped.read_text(encoding="utf-8"), scope="global", path=shipped
            ),
        )
    except (profiles.ProfileError, OSError):
        return False


def _shipped_profiles_record(paths: Paths) -> Path:
    """File mapping shipped profile name → sha256 of the pack content last installed."""
    return paths.state / "shipped-profiles.json"


def _shipped_digest(shipped: Path) -> str:
    return "sha256:" + hashlib.sha256(shipped.read_bytes()).hexdigest()


def _record_shipped_profile(paths: Paths, name: str, shipped: Path) -> None:
    """Remember which shipped profile content ``init --starter``/``profile refresh`` used.

    Lets ``doctor`` tell an intentional user customization (pack unchanged since then)
    apart from a stale profile the shipped pack has moved past.
    """
    record = _shipped_profiles_record(paths)
    try:
        data = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    data[name] = _shipped_digest(shipped)
    atomic_write_text(record, json.dumps(data, indent=2, sort_keys=True) + "\n")


def _recorded_shipped_digest(paths: Paths, name: str) -> str | None:
    try:
        data = json.loads(_shipped_profiles_record(paths).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get(name)
    return value if isinstance(value, str) else None


def _profile_is_superset(local: profiles.Profile, shipped: profiles.Profile) -> bool:
    """True when ``local`` keeps shipped agents/models/policy and only customizes the rest.

    Adding or removing skills/assignments is normal use; removing a shipped agent
    default or altering profile settings/models is still a divergence worth flagging.
    """
    if (
        local.name != shipped.name
        or local.host != shipped.host
        or local.description != shipped.description
        or local.policy != shipped.policy
    ):
        return False
    for agent_id, on in shipped.agents.items():
        if on and not local.agents.get(agent_id, False):
            return False
    return all(local.models.get(agent_id) == model for agent_id, model in shipped.models.items())


def _profile_customizes_shipped(target: Path, shipped: Path) -> bool:
    """True when ``target`` only adds to ``shipped`` (semantic superset); False on error."""
    try:
        return _profile_is_superset(
            profiles.parse_profile(target.read_text(encoding="utf-8"), scope="global", path=target),
            profiles.parse_profile(
                shipped.read_text(encoding="utf-8"), scope="global", path=shipped
            ),
        )
    except (profiles.ProfileError, OSError):
        return False


def _write_profile_toggle(
    paths: Paths, profile_name: str, component: Component, value: bool
) -> bool:
    """Set ``component``'s toggle in the editable profile; returns True when it changed.

    The profile owns ``enabled`` (docs/SPEC.md §8/§11); the store record no longer does.
    """
    profile = _load_editable_profile(paths, profile_name)
    target = profile.skills if component.kind == Kind.skill.value else profile.agents
    if target.get(component.id, False) == value:
        return False
    if value:
        target[component.id] = True
    else:
        target.pop(component.id, None)
    profiles.save_global(paths, profile)
    return True


def _print_bool_map(title: str, mapping: dict[str, bool], noun: str) -> None:
    if not mapping:
        console.print(f"[dim]sem {noun}[/dim]")
        return
    table = Table(title=title)
    table.add_column("id", no_wrap=True)
    table.add_column("enabled", no_wrap=True)
    for key in sorted(mapping):
        table.add_row(key, "yes" if mapping[key] else "no")
    console.print(table)


def _format_limits(limits: object) -> str:
    if hasattr(limits, "model_dump"):
        limits = limits.model_dump()
    if isinstance(limits, dict):
        return ", ".join(f"{key}={value}" for key, value in sorted(limits.items()))
    return str(limits)


def _merged(
    paths: Paths, project_root: Path | None
) -> tuple[list[Component], list[discovery.Issue]]:
    result = discovery.discover(paths, project_root)
    merged: dict[str, Component] = {
        candidate.id: registry.from_candidate(candidate) for candidate in result.candidates
    }
    for record in registry.list_components(paths):
        merged[record.id] = record
    return [merged[key] for key in sorted(merged)], result.issues


def _slug_of(component: Component) -> str:
    return component.id.split("/", 1)[-1]


def _load_meta(root: Path, kind: Kind, slug: str) -> manifest.ComponentMeta | None:
    """Best-effort manifest load from a snapshot dir; never from the live source.

    The engine only ever sees snapshot bytes (TOCTOU/T4, determinism §3.4). ``slug``
    is passed so the directory-name check is skipped for the hash-named snapshot.
    """
    loader = manifest.load_skill if kind is Kind.skill else manifest.load_agent
    try:
        return loader(root, slug=slug)
    except ManifestError:
        return None


def _agent_meta(paths: Paths, component: Component) -> manifest.ComponentMeta | None:
    if not component.digest:
        return None
    return _load_meta(store_path(paths, component.digest), Kind.agent, _slug_of(component))


def _desired_state(paths: Paths, profile_name: str, project_root: Path | None) -> DesiredState:
    """Build the host-neutral desired state from managed enabled+approved components.

    Two passes: skills first, so the adapter can resolve each skill's *actual* host id
    (preferred or ``gaara-local-<slug>`` collision fallback); agents then ``allow`` the
    actual ids of the skills they are assigned to (docs/SPEC.md §2.3). A skill that is
    not being installed is never allowed by its preferred id (F-P5-3).
    """
    effective = _resolve_effective(paths, profile_name, project_root)
    enabled_ids = {
        component_id
        for mapping in (effective.agents, effective.skills)
        for component_id, is_on in mapping.items()
        if is_on
    }
    records = [
        component
        for component in registry.list_components(paths)
        if component.id in enabled_ids
        and component.audit_status in _ACTIVATABLE
        and component.digest
    ]

    skills: list[DesiredSkill] = []
    for component in records:
        if component.kind == Kind.skill.value and component.digest:
            skills.append(
                DesiredSkill(
                    component_id=component.id,
                    host_id=opencode.host_id_for(component.id, component.kind),
                    digest=component.digest,
                )
            )

    host_map = opencode.resolve_skill_host_ids(paths, tuple(skills))

    # Agents being installed in this same desired state: the delegation allowlist
    # intersects ``routing.delegates_to`` with exactly these (plan §8.2).
    agent_record_ids = {component.id for component in records if component.kind == Kind.agent.value}

    agents: list[DesiredAgent] = []
    for component in records:
        if component.kind != Kind.agent.value or not component.digest:
            continue
        meta = _agent_meta(paths, component)
        manifest_obj = meta.manifest if meta is not None else None
        description = (
            (meta.description if meta is not None else None)
            or component.description
            or component.name
        )
        mode = getattr(manifest_obj, "mode", None) or "subagent"
        model = effective.models.get(component.id) or getattr(manifest_obj, "model", None)
        prompt_path = getattr(manifest_obj, "prompt", None) or "PROMPT.md"
        permissions = getattr(manifest_obj, "permissions", None) or {}
        declared = {
            action: getattr(effect, "value", effect) for action, effect in permissions.items()
        }
        routing = getattr(manifest_obj, "routing", None)
        delegates = tuple(getattr(routing, "delegates_to", ()) or ())
        subagent_allowlist: tuple[str, ...] | None = None
        if delegates and declared.get("subagent") != "deny":
            subagent_allowlist = tuple(
                dict.fromkeys(
                    opencode.host_id_for(delegate, Kind.agent.value)
                    for delegate in delegates
                    if delegate in agent_record_ids
                )
            )
        assigned = resolver.assigned_skills(effective, component.id)
        allowed = tuple(host_map[skill_id] for skill_id in assigned if skill_id in host_map)
        agents.append(
            DesiredAgent(
                component_id=component.id,
                host_id=opencode.host_id_for(component.id, component.kind),
                digest=component.digest,
                description=description,
                mode=mode,
                prompt_path=prompt_path,
                allowed_skill_host_ids=allowed,
                model=model,
                permissions=declared,
                capabilities=tuple(
                    getattr(capability, "value", capability)
                    for capability in (getattr(manifest_obj, "capabilities", None) or [])
                ),
                subagent_allowlist=subagent_allowlist,
            )
        )

    return DesiredState(profile=profile_name, skills=tuple(skills), agents=tuple(agents))


def _exit_on_conflict(plan: object) -> None:
    conflicts = [op for op in getattr(plan, "ops", []) if op.action == "conflict"]
    for op in conflicts:
        console.print(f"[red]conflict[/red]: {op.path} ({op.reason or op.component_id})")
    if conflicts:
        raise typer.Exit(EXIT_CONFLICT)


def _print_plan(plan: object, *, prefix: str = "") -> None:
    ops = getattr(plan, "ops", [])
    if not ops:
        console.print("[dim]nothing to install[/dim]")
        return
    for op in ops:
        suffix = f" ({op.reason})" if op.reason else ""
        console.print(f"{prefix}{op.action}: {op.path}{suffix}")


def _stored_findings(component: Component) -> list[security.Finding]:
    """Rebuild Findings from the persisted dicts; skip malformed entries."""
    findings: list[security.Finding] = []
    for raw in component.findings:
        try:
            findings.append(security.Finding(**raw))
        except (TypeError, ValueError):
            continue
    return findings


def _baseline_split(
    component_id: str, findings: list[security.Finding]
) -> tuple[list[security.Finding], list[security.Finding]] | None:
    """``(known, new)`` when a baseline entry pins this component; else ``None``.

    ``None`` means no suppression (absent baseline): the caller decides on every
    finding, as before (D5). Suppression is keyed on the finding set, not the content
    digest, so it is exec-bit-insensitive and applies on every OS.
    """
    known = baseline.known_for(baseline.load(), component_id)
    return None if known is None else baseline.split(findings, known)


def _decide(
    parts: tuple[list[security.Finding], list[security.Finding]] | None,
    findings: list[security.Finding],
    strict: bool,
) -> str:
    """Audit status with baseline suppression (D5).

    No baseline → decide on every finding. With a baseline: NEW findings drive the
    decision; if every finding is known the component stays ``audited_with_findings``
    (activatable, no approval); an empty scan is ``audited_no_findings``.
    """
    if parts is None:
        return security.decide(findings, strict=strict)
    _known, new_findings = parts
    if new_findings:
        return security.decide(new_findings, strict=strict)
    if findings:
        return "audited_with_findings"
    return security.decide(findings, strict=strict)


def _print_permissions(meta: manifest.ComponentMeta | None) -> None:
    """Declared-capability summary for agents (docs/SECURITY_MODEL.md §3, T3)."""
    if meta is None or meta.manifest is None:
        console.print("[dim]permissions: manifest could not be loaded[/dim]")
        return
    capabilities = ", ".join(meta.capabilities) or "none"
    permissions = (
        ", ".join(f"{key}={value}" for key, value in sorted(meta.declared_permissions.items()))
        or "none"
    )
    console.print(f"capabilities: {capabilities}")
    console.print(f"permissions: {permissions}")


def _snapshot_and_audit(
    paths: Paths, component: Component, *, strict: bool = False, verbose: bool = False
) -> str:
    """Snapshot, scan and persist the audit result. Exits on rejection/block.

    Phase 3 flow: feed agent rules from the manifest, scan the snapshot with
    ``scan_component`` and ``reassess`` against the previous audit so a scanner
    upgrade that does not change the finding set keeps the prior approval
    (``approval_carried_forward``), per docs/SECURITY_MODEL.md §8.5.
    """
    if not component.source_path:
        console.print(f"[red]{component.id}[/red] has no source path")
        raise typer.Exit(EXIT_VALIDATION)

    # Previous audit only matters once a snapshot/digest already exists.
    previous = None
    if component.digest:
        previous = {
            "audit_status": component.audit_status,
            "findings": component.findings,
            "findings_digest": component.findings_digest,
        }

    kind = Kind(component.kind)

    try:
        snap = snapshot(
            component.source_path,
            paths,
            allow_hardlinks=component.id.startswith("builtin/"),
        )
    except SnapshotError as error:
        console.print(f"[red]snapshot rejected[/red] ({error.code}): {error}")
        raise typer.Exit(EXIT_VALIDATION) from error

    # Load the manifest from the snapshot bytes, never the live source (T4 / §3.4).
    meta = _load_meta(snap.path, kind, _slug_of(component))

    console.print(f"snapshot {snap.digest} — {snap.file_count} files, {snap.total_bytes} bytes")
    result = security.scan_component(snap.path, kind=kind, manifest=meta.manifest if meta else None)

    # Versioned baseline (D5): suppress known findings, keyed on the finding set (not
    # the content digest, so it is exec-bit-insensitive). An absent entry suppresses
    # nothing; ``strict`` escalates NEW findings only.
    parts = _baseline_split(component.id, result.findings)
    if parts is not None:
        known_findings, new_findings = parts
        console.print(f"baseline: {len(known_findings)} known, {len(new_findings)} new")
        if new_findings:
            status = security.reassess(
                previous,
                security.ScanResult(findings=new_findings, files_scanned=result.files_scanned),
                strict=strict,
            )
        elif result.findings:
            # Everything is known: activatable without an approval prompt.
            status = "audited_with_findings"
        else:
            status = security.reassess(previous, result, strict=strict)
    else:
        status = security.reassess(previous, result, strict=strict)

    console.print(
        f"scanner {result.files_scanned} files, "
        + ", ".join(f"{name}={count}" for name, count in result.counts.items() if count)
    )
    _print_findings_with_baseline(result.findings, parts, verbose)
    if kind is Kind.agent:
        _print_permissions(meta)

    component.digest = snap.digest
    component.lifecycle = "snapshotted"
    component.snapshot_at = registry.utcnow()
    component.audit_status = status
    component.findings = [finding.to_dict() for finding in result.findings]
    component.scanner_version = security.SCANNER_VERSION
    component.ruleset_version = security.RULESET_VERSION
    component.findings_digest = result.findings_digest
    component.audited_at = registry.utcnow()
    registry.save(paths, component)

    if status == "blocked":
        console.print("[red]blocked[/red]: critical findings cannot be enabled")
        raise typer.Exit(EXIT_SECURITY)
    if status == "approval_carried_forward":
        console.print(
            "[green]approval carried forward[/green]: scanner/rule change only; "
            "prior approval still valid"
        )
    return status


def _enable(
    paths: Paths,
    component_id: str,
    *,
    yes: bool,
    strict: bool,
    project_root: Path | None,
    noun: str,
    profile: str,
    verbose: bool = False,
) -> None:
    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        known = ", ".join(item.id for item in _merged(paths, project_root)[0]) or "none"
        console.print(f"[red]unknown {noun}:[/red] {component_id} (known: {known})")
        raise typer.Exit(EXIT_USAGE)

    if component.kind == Kind.agent.value:
        # §7.1: report unsatisfied dependencies as warnings; never block the enable.
        # Treat this agent as enabled so ``check_dependencies`` evaluates it.
        effective = _resolve_effective(
            paths, profile, project_root, overrides={"agents": {component.id: True}}
        )
        known_map = resolver.known_components(paths, project_root)
        wanted = [
            diagnostic
            for diagnostic in resolver.check_dependencies(effective, known_map)
            if component.id in diagnostic.message
        ]
        if wanted:
            console.print("[yellow]dependency warnings[/yellow] (non-fatal)")
            _print_diagnostics(wanted)

    if component.digest and component.audit_status in {"blocked", "modified_since_audit"}:
        if noun == "skill":
            hint = f"run `gaara skill refresh {component.id}` first."
        else:
            hint = (
                "fix the agent content (PROMPT.md/agent.yaml) and re-import with "
                "`gaara agent add <path>`."
            )
        console.print(f"[red]{component.id}[/red] is {component.audit_status}; {hint}")
        raise typer.Exit(EXIT_SECURITY)

    if not component.digest:
        _snapshot_and_audit(paths, component, strict=strict, verbose=verbose)
    else:
        # Already snapshotted: re-decide the stored findings under the effective
        # policy so a later trusted strict project/profile cannot be bypassed by the
        # documented `add` -> `enable` flow (F4 residual). The baseline suppresses
        # known findings so a pinned builtin re-enables without a fresh approval (D5).
        findings = _stored_findings(component)
        parts = _baseline_split(component.id, findings)
        decision = _decide(parts, findings, strict)
        if decision == "blocked":
            console.print(f"[red]blocked[/red]: {component.id} findings cannot be enabled")
            raise typer.Exit(EXIT_SECURITY)
        if decision == "approval_required" and component.audit_status not in {
            "approved_by_user",
            "approval_carried_forward",
        }:
            if not yes:
                console.print("[yellow]not enabled[/yellow]: strict policy requires approval")
                raise typer.Exit(EXIT_SECURITY)
            component.audit_status = "approved_by_user"
        elif component.audit_status == "approval_carried_forward":
            console.print(
                "[green]approval carried forward[/green]: prior approval valid, no new prompt"
            )

    carried_forward = component.audit_status == "approval_carried_forward"
    if not (component.activatable or carried_forward):
        if not yes:
            console.print("[yellow]not enabled[/yellow]: decision pending")
            raise typer.Exit(EXIT_SECURITY)
        component.audit_status = "approved_by_user"

    if not yes:
        if not sys.stdin.isatty():
            console.print("[red]confirmation required[/red]: use --yes in non-interactive mode")
            raise typer.Exit(EXIT_USAGE)
        if strict:
            # Strict mode requires typing the id (docs/SPEC.md §3.2).
            typed = typer.prompt(
                f"Type {component.id} to enable {component.id} ({component.audit_status})"
            )
            if typed.strip() != component.id:
                console.print("aborted; confirmation did not match")
                raise typer.Exit(0)
        elif not typer.confirm(f"Enable {component.id} ({component.audit_status})?", default=False):
            console.print("aborted; nothing enabled")
            raise typer.Exit(0)

    registry.save(paths, component)
    _write_profile_toggle(paths, profile, component, True)
    console.print(f"[green]enabled[/green] {component.id}")


def _surface_frontmatter_problems(skill_dir: Path, *, apply: bool, check_name: bool = True) -> None:
    """Warn (or abort on ``--apply``) when a skill's ``SKILL.md`` frontmatter is bad.

    The host authorizes by the DIRECTORY slug, so a mismatched/missing frontmatter
    is a silent footgun: without ``--apply`` we only warn and continue (exit 0);
    with ``--apply`` we refuse to import/enable (EXIT_USAGE).
    """
    problems = manifest.validate_skill_frontmatter(skill_dir, check_name=check_name)
    if not problems:
        return
    listing = "\n".join(f"  - {problem}" for problem in problems)
    if apply:
        console.print(
            f"[red]frontmatter do SKILL.md inválido — corrija antes de --apply:[/red]\n{listing}"
        )
        raise typer.Exit(EXIT_USAGE)
    console.print(f"[yellow]aviso[/yellow]: frontmatter do SKILL.md:\n{listing}")


def _import_component(paths: Paths, raw_path: str, kind: Kind) -> str:
    directory = Path(raw_path).expanduser()
    if directory.is_symlink():
        console.print(f"[red]symlinked directories are rejected:[/red] {directory}")
        raise typer.Exit(EXIT_VALIDATION)
    directory = directory.resolve()
    if not directory.is_dir():
        console.print(f"[red]not a directory:[/red] {directory}")
        raise typer.Exit(EXIT_VALIDATION)

    loader = manifest.load_skill if kind is Kind.skill else manifest.load_agent
    try:
        meta = loader(directory)
    except ManifestError as error:
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error

    provenance = discovery.detect_provenance(directory)
    component = Component(
        id=f"local/{meta.slug}",
        kind=kind.value,
        name=meta.name,
        description=meta.description,
        origin="local",
        scope="global",
        provenance=provenance.value,
        source_path=str(directory),
    )
    existing = registry.load(paths, component.id)
    if existing is not None and existing.source_path != component.source_path:
        console.print(
            f"[red]conflict[/red]: {component.id} already registered from {existing.source_path}"
        )
        raise typer.Exit(EXIT_CONFLICT)

    _snapshot_and_audit(paths, component)
    console.print(
        f"[green]added[/green] {component.id} (disabled; run `gaara {kind.value} enable`)"
    )
    return component.id


def _agent_category(paths: Paths, component: Component) -> str | None:
    """Category for an agent from the registry record, its snapshot manifest or its
    source manifest (best-effort); ``None`` for skills, ``"community"`` fallback."""
    if component.kind != Kind.agent.value:
        return None
    if component.category:
        return component.category
    meta = _agent_meta(paths, component)
    if meta is None and component.source_path:
        try:
            meta = manifest.load_agent(Path(component.source_path), slug=_slug_of(component))
        except ManifestError:
            meta = None
    return (meta.category if meta is not None else None) or "community"


def _agent_delegates(paths: Paths, component: Component) -> tuple[str, ...]:
    """Delegation targets of an agent from its manifest ``routing.delegates_to``
    (snapshot or source manifest, best-effort). ``()`` for skills or no routing."""
    if component.kind != Kind.agent.value:
        return ()
    meta = _agent_meta(paths, component)
    if meta is None and component.source_path:
        try:
            meta = manifest.load_agent(Path(component.source_path), slug=_slug_of(component))
        except ManifestError:
            meta = None
    if meta is None or meta.manifest is None:
        return ()
    routing = getattr(meta.manifest, "routing", None)
    return tuple(getattr(routing, "delegates_to", ()) or ())


def _component_table(
    title: str, components: list[Component], enabled_ids: set[str], paths: Paths
) -> Table:
    table = Table(title=title)
    table.add_column("id", no_wrap=True)
    table.add_column("state", no_wrap=True)
    table.add_column("audit", no_wrap=True)
    table.add_column("enabled", no_wrap=True)
    table.add_column("category", no_wrap=True)
    for component in components:
        table.add_row(
            component.id,
            "snapshotted" if component.digest else component.lifecycle,
            _audit_label(component.audit_status),
            "yes" if component.id in enabled_ids else "no",
            _agent_category(paths, component) or "-",
        )
    return table


def _enabled_ids(paths: Paths, project_root: Path | None) -> set[str]:
    """Ids the effective (active) profile enables — the source of truth for ``enabled``."""
    effective = _resolve_effective(paths, _active_name(paths, None), project_root)
    return {
        component_id
        for mapping in (effective.agents, effective.skills)
        for component_id, is_on in mapping.items()
        if is_on
    }


def _list(paths: Paths, project_root: Path | None, kind: Kind, title: str, noun: str) -> None:
    components, issues = _merged(paths, project_root)
    selected = [component for component in components if component.kind == kind.value]
    if not selected:
        console.print(f"[dim]nenhum {noun} encontrado em {paths.config}[/dim]")
        _print_issues(issues)
        return
    console.print(_component_table(title, selected, _enabled_ids(paths, project_root), paths))
    _print_issues(issues)


@skill_app.command("list")
def skill_list(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    agent: str | None = typer.Option(
        None, "--agent", help="Show the assigned/candidate skill view for one agent id."
    ),
    profile: str | None = typer.Option(None, "--profile", help="Profile to resolve for --agent."),
) -> None:
    """List discovered and registered skills, or one agent's skill view."""
    paths = _paths()
    project_root = _project_root(project)
    if agent is None:
        _list(paths, project_root, Kind.skill, "Skills", "skill")
        return
    agent_id = _resolve_component_id(paths, agent, Kind.agent.value, project_root)
    _list_agent_skills(paths, agent_id, _active_name(paths, profile), project_root)


def _agent_skills_view(
    paths: Paths, agent_id: str, profile: str, project_root: Path | None
) -> tuple[resolver.EffectiveProfile, dict[str, resolver.KnownComponent], list[str], list]:
    """Shared view for the human table and ``--json``: effective, known, assigned, candidates."""
    effective = _resolve_effective(paths, profile, project_root)
    known = resolver.known_components(paths, project_root)
    assigned = resolver.assigned_skills(effective, agent_id)
    suggestions = resolver.candidate_skills(paths, effective, agent_id, project_root=project_root)
    return effective, known, assigned, suggestions


def _agent_skills_json(
    paths: Paths, agent_id: str, profile: str, project_root: Path | None
) -> dict:
    """Machine-readable ``agent skills list --json`` payload (mirrors ``list --json``)."""
    effective, known, assigned, suggestions = _agent_skills_view(
        paths, agent_id, profile, project_root
    )
    assigned_set = set(assigned)
    return {
        "agent": agent_id,
        "assigned": [
            {
                "id": skill_id,
                "enabled": bool(effective.skills.get(skill_id, False)),
                "installed": bool(known.get(skill_id) and known[skill_id].installed),
            }
            for skill_id in assigned
        ],
        "candidates": [{"id": s.id, "tags": list(s.tags_matched)} for s in suggestions],
        "available": sorted(
            component_id
            for component_id, component in known.items()
            if component.kind == Kind.skill.value and component_id not in assigned_set
        ),
    }


def _list_agent_skills(
    paths: Paths, agent_id: str, profile: str, project_root: Path | None
) -> None:
    effective, known, assigned, suggestions = _agent_skills_view(
        paths, agent_id, profile, project_root
    )
    if assigned:
        table = Table(title=f"Skills atribuídas — {agent_id}")
        table.add_column("id", no_wrap=True)
        table.add_column("enabled", no_wrap=True)
        table.add_column("installed", no_wrap=True)
        for skill_id in assigned:
            known_skill = known.get(skill_id)
            table.add_row(
                skill_id,
                "yes" if effective.skills.get(skill_id, False) else "no",
                "yes" if known_skill is not None and known_skill.installed else "no",
            )
        console.print(table)
        disabled = [sid for sid in assigned if not effective.skills.get(sid, False)]
        if disabled:
            console.print(
                f"[yellow]lacuna:[/yellow] não habilitada: {', '.join(disabled)} "
                "— rode `gaara skill enable <skill>`"
            )
        console.print(
            "[dim]depois de habilitar/atribuir: rode `gaara install` (ou `gaara agent skills "
            f"add {agent_id} <skill> --apply`)[/dim]"
        )
    else:
        console.print(f"[dim]nenhuma skill atribuída para {agent_id}[/dim]")

    if suggestions:
        table = Table(title="Skills candidatas (sugestão por tag)")
        table.add_column("id", no_wrap=True)
        table.add_column("matched tags")
        for suggestion in suggestions:
            table.add_row(suggestion.id, ", ".join(suggestion.tags_matched))
        console.print(table)
        console.print("[dim]só sugestão — nunca aplicada automaticamente[/dim]")
    else:
        console.print("[dim]nenhuma skill candidata[/dim]")

    _print_diagnostics(effective.diagnostics)


@skill_app.command("enable")
def skill_enable(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
    strict: bool = typer.Option(False, "--strict", help="Apply strict thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show all findings even when the baseline suppresses them."
    ),
) -> None:
    """Snapshot, audit and enable one skill (single flow)."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.skill.value, project_root)
    known = registry.resolve(paths, component_id, project_root)
    if known is not None and known.source_path:
        _surface_frontmatter_problems(
            Path(known.source_path),
            apply=False,
            check_name=not component_id.startswith("builtin/"),
        )
    name = _active_name(paths, profile)
    effective_strict = strict or _resolve_effective(paths, name, project_root).policy.strict
    _enable(
        paths,
        component_id,
        yes=yes,
        strict=effective_strict,
        project_root=project_root,
        noun="skill",
        profile=name,
        verbose=verbose,
    )


@skill_app.command("refresh")
def skill_refresh(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    strict: bool = typer.Option(False, "--strict", help="Apply strict thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
) -> None:
    """Re-snapshot a skill from its source and audit the new content."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.skill.value, project_root)
    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        console.print(f"[red]unknown skill:[/red] {component_id}")
        raise typer.Exit(EXIT_USAGE)

    name = _active_name(paths, profile)
    effective_strict = strict or _resolve_effective(paths, name, project_root).policy.strict
    before = component.digest
    _snapshot_and_audit(paths, component, strict=effective_strict)

    if before is None:
        console.print(f"[green]audited[/green] {component.id} ({component.audit_status})")
    elif component.digest != before:
        _write_profile_toggle(paths, name, component, False)
        console.print(
            "[yellow]content changed[/yellow]: previous approval invalidated — "
            f"skill disabled until re-approved: run `gaara skill enable {component.id}` then "
            "`gaara install` (the next install removes it from the host in the meantime)"
        )
    else:
        console.print("[green]snapshot unchanged[/green]")


@skill_app.command("add")
def skill_add(
    path: str = typer.Argument(..., help="Path to a skill directory."),
    agent: list[str] = typer.Option(
        [], "--agent", "-a", help="Agent id/short name to assign to (repeatable)."
    ),
    apply: bool = typer.Option(False, "--apply", help="Also enable and install (one command)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the audit prompt (--apply)."),
    strict: bool = typer.Option(False, "--strict", help="Strict audit thresholds (--apply)."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Import a skill, then optionally assign it to agent(s) and install.

    Without ``--agent`` and in a terminal, prompts which agent(s) to assign to. With
    ``--apply`` it also enables the skill and materializes the host.
    """
    paths = _paths()
    project_root = _project_root(project)
    name = _active_name(paths, profile)
    _surface_frontmatter_problems(Path(path).expanduser(), apply=apply)
    skill_id = _import_component(paths, path, Kind.skill)

    if agent:
        chosen = [
            _resolve_component_id(paths, ref, Kind.agent.value, project_root) for ref in agent
        ]
    else:
        known = resolver.known_components(paths, project_root)
        agent_ids = [cid for cid, component in known.items() if component.kind == Kind.agent.value]
        chosen = _prompt_agents(agent_ids)
        if not chosen:
            console.print(
                "[dim]nenhum agente escolhido — use `gaara skill assign "
                f"{skill_id} <agente> <agente2>` depois[/dim]"
            )
            return

    for agent_id in chosen:
        _assign(paths, skill_id, agent_id, name, project_root, assign=True)

    if not apply:
        console.print(
            "[dim]próximo:[/dim] `gaara install` para materializar, ou rode com --apply "
            "(habilita + instala)"
        )
        return

    effective = _resolve_effective(paths, name, project_root)
    if not effective.skills.get(skill_id, False):
        _enable(
            paths,
            skill_id,
            yes=yes,
            strict=strict or effective.policy.strict,
            project_root=project_root,
            noun="skill",
            profile=name,
        )
    _apply_to_host(paths, project_root, name)
    console.print("[green]aplicado[/green] skill importada, habilitada, atribuída e instalada")


@agent_app.command("list")
def agent_list(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """List discovered and registered agents."""
    _list(_paths(), _project_root(project), Kind.agent, "Agentes", "agente")


@agent_app.command("add")
def agent_add(
    path: str = typer.Argument(..., help="Path to an agent directory with agent.yaml."),
) -> None:
    """Import a local agent (agent.yaml + prompt) from an explicit path."""
    _import_component(_paths(), path, Kind.agent)


@agent_app.command("enable")
def agent_enable(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/meu-agente"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
    strict: bool = typer.Option(False, "--strict", help="Apply strict thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ agents."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    apply: bool = typer.Option(False, "--apply", help="Also materialize to the host."),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show all findings even when the baseline suppresses them."
    ),
) -> None:
    """Audit and enable one agent."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.agent.value, project_root)
    name = _active_name(paths, profile)
    effective_strict = strict or _resolve_effective(paths, name, project_root).policy.strict
    _enable(
        paths,
        component_id,
        yes=yes,
        strict=effective_strict,
        project_root=project_root,
        noun="agent",
        profile=name,
        verbose=verbose,
    )
    if apply:
        _apply_to_host(paths, project_root, name)


def _project_config_problem(target: Path) -> str | None:
    """Reject a ``.gaara`` that is a symlink or resolves outside the project root."""
    gaara_dir = target / ".gaara"
    if gaara_dir.is_symlink():
        return (
            f"project .gaara is a symlink ({gaara_dir} -> {gaara_dir.resolve()}); "
            "it must be a real directory inside the project"
        )
    try:
        gaara_dir.resolve().relative_to(target.resolve())
    except ValueError:
        return (
            f"project .gaara resolves outside the project root ({gaara_dir.resolve()}); "
            "refusing to trust it"
        )
    except OSError:  # pragma: no cover - unresolved/looped path
        return f"cannot resolve project .gaara ({gaara_dir}); refusing to trust it"
    return None


@project_app.command("trust")
def project_trust(
    path: str = typer.Argument(".", help="Project root to trust."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
) -> None:
    """Allow reading .gaara/ of a project. Never approves components."""
    paths = _paths()
    target = Path(path).expanduser().resolve()
    if not target.is_dir():
        console.print(f"[red]not a directory:[/red] {target}")
        raise typer.Exit(EXIT_USAGE)

    problem = _project_config_problem(target)
    if problem:
        console.print(f"[red]{problem}[/red]")
        raise typer.Exit(EXIT_VALIDATION)

    current = trust.status(paths, target)
    if current["trusted"]:
        console.print(f"[green]already trusted[/green] {target}")
        return

    console.print(
        f"project: {target}\n"
        f"identity: {current['identity']}\n"
        "Trust allows reading .gaara/ and discovering candidates. It does not approve\n"
        "components, skip scanning/strict mode, or authorize scripts."
    )
    if not yes:
        if not sys.stdin.isatty():
            console.print("[red]confirmation required[/red]: use --yes in non-interactive mode")
            raise typer.Exit(EXIT_USAGE)
        if not typer.confirm("Trust this project?", default=False):
            console.print("aborted; nothing trusted")
            raise typer.Exit(0)

    entry = trust.trust(paths, target)
    console.print(f"[green]trusted[/green] {entry.path}")


@project_app.command("untrust")
def project_untrust(path: str = typer.Argument(".", help="Project root to untrust.")) -> None:
    """Revoke trust; .gaara/ stops being read."""
    paths = _paths()
    if trust.untrust(paths, path):
        console.print(f"[green]untrusted[/green] {Path(path).expanduser().resolve()}")
    else:
        console.print(f"[dim]not trusted[/dim] {Path(path).expanduser().resolve()}")


@project_app.command("status")
def project_status(path: str = typer.Argument(".", help="Project root to inspect.")) -> None:
    """Show trust state and identity for a project."""
    target = Path(path).expanduser().resolve()
    problem = _project_config_problem(target)
    if problem:
        console.print(f"[red]{problem}[/red]")
        raise typer.Exit(EXIT_VALIDATION)
    state = trust.status(_paths(), target)
    console.print(f"path: {state['path']}")
    console.print(f"identity: {state['identity']}")
    console.print(f"has .gaara/: {'yes' if state['has_project_dir'] else 'no'}")
    if state["trusted"]:
        console.print("[green]trusted[/green]")
    elif state["requires_re_trust"]:
        console.print("[yellow]identity changed[/yellow]: run `gaara project trust` again")
    else:
        console.print("not trusted")


@profile_app.command("list")
def profile_list(
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
) -> None:
    """List global profiles (from <config>/profiles/)."""
    paths = _paths()
    names = _profile_names(paths)
    if json_output:
        active = profiles.get_active(paths)
        rows = [{"name": name, "active": name == active} for name in sorted(names)]
        print(json.dumps(rows, ensure_ascii=False))
        raise typer.Exit(0)
    if not names:
        console.print(f"[dim]no global profiles in {profiles.profiles_dir(paths)}[/dim]")
        return
    table = Table(title="Profiles")
    table.add_column("name", no_wrap=True)
    for name in names:
        table.add_row(name)
    console.print(table)


@profile_app.command("show")
def profile_show(
    name: str = typer.Argument(..., help="Profile name (e.g. default)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    full: bool = typer.Option(False, "--full", help="Show the detailed per-component tables."),
) -> None:
    """Resolve a profile and print the effective configuration."""
    paths = _paths()
    effective = _resolve_effective(paths, name, _project_root(project))

    if full:
        console.print(f"profile: {effective.name}")
        console.print(f"host: {effective.host}")
        console.print(f"layers: {', '.join(effective.layers) if effective.layers else 'none'}")

        _print_bool_map("Agentes", effective.agents, "agentes")
        _print_bool_map("Skills", effective.skills, "skills")

        if effective.assignments:
            table = Table(title="Atribuições")
            table.add_column("agent", no_wrap=True)
            table.add_column("skills")
            for agent_id in sorted(effective.assignments):
                table.add_row(agent_id, ", ".join(effective.assignments[agent_id]) or "-")
            console.print(table)
        else:
            console.print("[dim]sem atribuições[/dim]")

        if effective.models:
            table = Table(title="Modelos")
            table.add_column("agent", no_wrap=True)
            table.add_column("model")
            for component_id in sorted(effective.models):
                table.add_row(component_id, effective.models[component_id])
            console.print(table)
        else:
            console.print("[dim]sem modelos[/dim]")
    else:
        # Compact default: one summary line per axis + one row per agent, so the
        # panel dialog fits without scrolling. Detail stays behind ``--full``.
        layers = ", ".join(effective.layers) if effective.layers else "none"
        console.print(f"profile: {effective.name} · host: {effective.host} · layers: {layers}")
        console.print(
            f"agentes {sum(effective.agents.values())}/{len(effective.agents)} · "
            f"skills {sum(effective.skills.values())}/{len(effective.skills)} · "
            f"modelos {len(effective.models)}"
        )
        if effective.agents:
            table = Table(title="Agentes")
            table.add_column("agent", no_wrap=True)
            table.add_column("on", no_wrap=True)
            table.add_column("model", no_wrap=True)
            table.add_column("skills", no_wrap=True)
            for agent_id in sorted(effective.agents):
                table.add_row(
                    agent_id.rsplit("/", 1)[-1],
                    "yes" if effective.agents[agent_id] else "no",
                    effective.models.get(agent_id, "—"),
                    str(len(effective.assignments.get(agent_id, []))),
                )
            console.print(table)
        else:
            console.print("[dim]sem agentes[/dim]")

    policy = effective.policy
    console.print(
        "policy: "
        f"strict={policy.strict} "
        f"scanner_enabled={policy.scanner_enabled} "
        f"limits={_format_limits(policy.limits)}"
    )
    _print_diagnostics(effective.diagnostics)


@profile_app.command("validate")
def profile_validate(
    profile: str | None = typer.Option(None, "--profile", help="Profile to validate."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    strict: bool = typer.Option(False, "--strict", help="Treat warnings as fatal."),
) -> None:
    """Resolve a profile and check references and dependencies."""
    paths = _paths()
    project_root = _project_root(project)
    name = _active_name(paths, profile)
    try:
        effective = resolver.resolve(paths, profile=name, project_root=project_root)
    except (resolver.ResolveError, profiles.ProfileError) as error:
        _fail_profile(paths, name, error)

    known = resolver.known_components(paths, project_root=project_root)
    diagnostics = list(effective.diagnostics)
    diagnostics.extend(resolver.check_dependencies(effective, known))
    _print_diagnostics(diagnostics)

    fatal = {"reference_missing", "dependency_missing", "delegates_to_missing"}
    problems = diagnostics if strict else [d for d in diagnostics if d.code in fatal]
    if problems:
        raise typer.Exit(EXIT_VALIDATION)
    console.print("[green]ok[/green]")


@app.command("audit")
def audit(
    component_id: str | None = typer.Argument(None, help="Component id; omit with --all."),
    all_components: bool = typer.Option(False, "--all", help="Audit every registered component."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
    strict: bool = typer.Option(False, "--strict", help="Apply strict decision thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ components."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Show all findings even when the baseline suppresses them."
    ),
) -> None:
    """Scan a component snapshot and report findings + decision (diagnostic; exit 0)."""
    paths = _paths()
    project_root = _project_root(project)
    name = _active_name(paths, profile)
    effective_strict = strict or _resolve_effective(paths, name, project_root).policy.strict

    if all_components:
        _audit_all(paths, effective_strict, json_output)
        return

    if component_id is None:
        console.print("[red]missing component id[/red]: pass an id or --all")
        raise typer.Exit(EXIT_USAGE)

    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        if json_output:
            print(json.dumps({"error": "unknown_component", "component_id": component_id}))
        else:
            console.print(f"[red]unknown component:[/red] {component_id}")
        raise typer.Exit(EXIT_USAGE)

    kind = Kind(component.kind)

    if component.digest:
        try:
            root = revalidate(paths, component.digest)
        except SnapshotError as error:
            console.print(f"[red]store error[/red] ({error.code}): {error}")
            raise typer.Exit(EXIT_INTEGRITY) from error
    elif component.source_path:
        try:
            snap = snapshot(
                component.source_path,
                paths,
                allow_hardlinks=component.id.startswith("builtin/"),
            )
        except SnapshotError as error:
            console.print(f"[red]snapshot rejected[/red] ({error.code}): {error}")
            raise typer.Exit(EXIT_VALIDATION) from error
        root = snap.path
    else:
        console.print(f"[red]{component.id}[/red] has no source path")
        raise typer.Exit(EXIT_VALIDATION)

    # Manifest comes from the snapshot bytes, never the live source (T4 / §3.4).
    meta = _load_meta(root, kind, _slug_of(component))
    result = security.scan_component(root, kind=kind, manifest=meta.manifest if meta else None)
    parts = _baseline_split(component.id, result.findings)
    known_findings, new_findings = parts if parts is not None else ([], [])
    decision = _decide(parts, result.findings, effective_strict)

    if json_output:
        payload = {**result.to_dict(), "decision": decision}
        payload["component_id"] = component_id
        payload["findings_digest"] = result.findings_digest
        if parts is not None:
            payload["baseline"] = {"known": len(known_findings), "new": len(new_findings)}
        print(json.dumps(payload, indent=2, sort_keys=True))
        return

    console.print(f"component: {component.id} ({kind.value})")
    if parts is not None:
        console.print(f"baseline: {len(known_findings)} known, {len(new_findings)} new")
    _print_findings_with_baseline(result.findings, parts, verbose)
    if kind is Kind.agent:
        _print_permissions(meta)
    counts = ", ".join(f"{name}={count}" for name, count in result.counts.items() if count)
    console.print(f"summary {result.files_scanned} files, {counts or 'clean'}")
    console.print(f"worst: {result.worst or 'none'}")
    console.print(f"findings_digest: {result.findings_digest}")
    console.print(f"decision: {decision}")


def _audit_payload(paths: Paths, component: Component, strict: bool) -> dict:
    """Scan one component; returns the JSON payload. Raises ``SnapshotError``."""
    kind = Kind(component.kind)
    if component.digest:
        root = revalidate(paths, component.digest)
    elif component.source_path:
        snap = snapshot(
            component.source_path,
            paths,
            allow_hardlinks=component.id.startswith("builtin/"),
        )
        root = snap.path
    else:
        raise SnapshotError("no_source", f"{component.id} has no source path")

    meta = _load_meta(root, kind, _slug_of(component))
    result = security.scan_component(root, kind=kind, manifest=meta.manifest if meta else None)
    parts = _baseline_split(component.id, result.findings)
    decision = _decide(parts, result.findings, strict)
    payload = {**result.to_dict(), "decision": decision}
    payload["component_id"] = component.id
    payload["kind"] = kind.value
    payload["findings_digest"] = result.findings_digest
    if parts is not None:
        known_findings, new_findings = parts
        payload["baseline"] = {"known": len(known_findings), "new": len(new_findings)}
    return payload


def _audit_all(paths: Paths, strict: bool, json_output: bool) -> None:
    """Run the single-audit logic over every registered component (diagnostic)."""
    components = registry.list_components(paths)
    payloads: list[dict] = []
    for component in components:
        try:
            payloads.append(_audit_payload(paths, component, strict))
        except SnapshotError as error:
            payloads.append(
                {"component_id": component.id, "error": error.code, "message": str(error)}
            )

    if json_output:
        print(json.dumps(payloads, indent=2, sort_keys=True))
        return

    if not payloads:
        console.print("[dim]no registered components to audit[/dim]")
        return
    table = Table(title="Audit — all components")
    for column in ("component", "kind", "decision", "findings", "worst"):
        table.add_column(column, overflow="fold")
    for payload in payloads:
        if "error" in payload:
            table.add_row(payload["component_id"], "-", f"[red]{payload['error']}[/red]", "-", "-")
            continue
        table.add_row(
            payload["component_id"],
            payload["kind"],
            payload["decision"],
            str(payload.get("counts", {}).get("total", 0)),
            str(payload.get("worst") or "none"),
        )
    console.print(table)
    console.print(f"[dim]{len(payloads)} component(s) audited[/dim]")


def _references(paths: Paths, component_id: str, kind: str, project_root: Path | None) -> list[str]:
    """Human-readable references that block removing ``component_id``."""
    references: list[str] = []
    known = resolver.known_components(paths, project_root)
    if kind == Kind.skill.value:
        for other in known.values():
            if other.kind == Kind.agent.value and component_id in other.required_skills:
                references.append(f"required_skills of {other.id}")
        for name in _profile_names(paths):
            try:
                profile = profiles.load_global(paths, name)
            except profiles.ProfileError:
                continue
            for agent_id, skills in profile.assignments.items():
                if component_id in skills:
                    references.append(f"assigned to {agent_id} in profile {name!r}")
    else:
        for other in known.values():
            if other.kind == Kind.agent.value and component_id in other.delegates_to:
                references.append(f"delegates_to of {other.id}")
        for name in _profile_names(paths):
            try:
                profile = profiles.load_global(paths, name)
            except profiles.ProfileError:
                continue
            if profile.agents.get(component_id, False):
                references.append(f"enabled in profile {name!r}")
            if component_id in profile.assignments:
                references.append(f"assigned in profile {name!r}")
            if component_id in profile.models:
                references.append(f"has a model override in profile {name!r}")
    return references


def _purge_agent_from_profiles(paths: Paths, agent_id: str) -> None:
    """Drop ``agent_id`` from every global profile (``agent remove --force``)."""
    for name in _profile_names(paths):
        try:
            profile = profiles.load_global(paths, name)
        except profiles.ProfileError:
            continue
        changed = profile.agents.pop(agent_id, None) is not None
        changed = profile.assignments.pop(agent_id, None) is not None or changed
        changed = profile.models.pop(agent_id, None) is not None or changed
        if changed:
            profiles.save_global(paths, profile)


def _purge_skill_from_profiles(paths: Paths, skill_id: str) -> bool:
    """Drop ``skill_id`` from every global profile (``skill remove``)."""
    changed_any = False
    for name in _profile_names(paths):
        try:
            profile = profiles.load_global(paths, name)
        except profiles.ProfileError:
            continue
        changed = profile.skills.pop(skill_id, None) is not None
        for agent_id in list(profile.assignments):
            skills = profile.assignments[agent_id]
            if skill_id not in skills:
                continue
            remaining = [item for item in skills if item != skill_id]
            if remaining:
                profile.assignments[agent_id] = remaining
            else:
                profile.assignments.pop(agent_id)
            changed = True
        if changed:
            profiles.save_global(paths, profile)
            changed_any = True
    return changed_any


def _disable(paths: Paths, component_id: str, project_root: Path | None, noun: str) -> None:
    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        console.print(f"[red]unknown {noun}:[/red] {component_id}")
        raise typer.Exit(EXIT_USAGE)
    if not _write_profile_toggle(paths, _active_name(paths, None), component, False):
        console.print(f"[dim]already disabled[/dim] {component.id}")
        return
    console.print(f"[green]disabled[/green] {component.id}")


def _warn_delegators(paths: Paths, component_id: str, project_root: Path | None) -> None:
    """Warn which *enabled* agents delegate ``component_id`` (they lose the delegate)."""
    enabled = _enabled_ids(paths, project_root)
    delegators = [
        other.id
        for other in resolver.known_components(paths, project_root).values()
        if other.kind == Kind.agent.value
        and component_id in other.delegates_to
        and other.id in enabled
    ]
    if delegators:
        console.print(
            f"[yellow]warning:[/yellow] agents delegate {component_id}: {', '.join(delegators)}"
        )


def _remove(
    paths: Paths,
    component_id: str,
    project_root: Path | None,
    *,
    force: bool,
    noun: str,
) -> None:
    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        console.print(f"[red]unknown {noun}:[/red] {component_id}")
        raise typer.Exit(EXIT_USAGE)

    references = _references(paths, component.id, component.kind, project_root)
    if references and not force:
        console.print(f"[red]cannot remove {component.id}[/red]: still referenced by")
        for reference in references:
            console.print(f"  - {reference}")
        console.print("[dim]pass --force to remove anyway[/dim]")
        raise typer.Exit(EXIT_CONFLICT)

    registry.remove(paths, component.id)
    console.print(f"[green]removed[/green] {component.id}")

    if noun == "skill":
        profile_changed = _purge_skill_from_profiles(paths, component.id)
        host_changed = _apply_to_host(paths, project_root, _active_name(paths, None))
        if profile_changed or host_changed:
            console.print(f"[green]removed from the host[/green] {component.id}")
    elif force and noun == "agent":
        _purge_agent_from_profiles(paths, component.id)
        _apply_to_host(paths, project_root, _active_name(paths, None))
        console.print(f"[green]removed from the host[/green] {component.id}")


def _assign(
    paths: Paths,
    skill_id: str,
    agent_id: str,
    profile_name: str,
    project_root: Path | None,
    *,
    assign: bool,
) -> None:
    known = resolver.known_components(paths, project_root)
    for component_id, wanted in ((skill_id, Kind.skill), (agent_id, Kind.agent)):
        component = known.get(component_id)
        if component is None or component.kind != wanted.value:
            console.print(f"[red]unknown {wanted.value}:[/red] {component_id}")
            raise typer.Exit(EXIT_USAGE)

    skill = registry.resolve(paths, skill_id, project_root)
    if skill is not None and skill.audit_status in {"blocked", "modified_since_audit"}:
        console.print(
            f"[red]refusing to assign[/red] {skill_id}: audit state is {skill.audit_status!r}"
        )
        raise typer.Exit(EXIT_SECURITY)

    profile = _load_editable_profile(paths, profile_name)
    current = list(profile.assignments.get(agent_id, []))
    if assign:
        if skill_id in current:
            console.print(f"[dim]already assigned[/dim] {skill_id} -> {agent_id}")
            return
        current.append(skill_id)
        verb = "assigned"
    else:
        if skill_id not in current:
            console.print(f"[dim]not assigned[/dim] {skill_id} -> {agent_id}")
            return
        current.remove(skill_id)
        verb = "unassigned"

    if current:
        profile.assignments[agent_id] = current
    else:
        profile.assignments.pop(agent_id, None)
    profiles.save_global(paths, profile)
    console.print(f"[green]{verb}[/green] {skill_id} -> {agent_id} (profile {profile_name!r})")


def _doctor_context(paths: Paths, profile: str, project_root: Path | None) -> None:
    """Print the approximate per-agent context cost (docs/ROADMAP.md Fase 4)."""
    effective = _resolve_effective(paths, profile, project_root)
    report = context_report.estimate(paths, effective, project_root=project_root)

    table = Table(title=f"Context estimate — {report.profile}")
    for column in ("agent", "prompt bytes", "skills", "total bytes", "≈ tokens"):
        table.add_column(column, justify="left" if column == "agent" else "right")
    for agent in sorted(report.agents, key=lambda item: item.approx_total_tokens, reverse=True):
        table.add_row(
            agent.agent_id,
            str(agent.prompt_bytes),
            str(len(agent.skills)),
            str(agent.total_bytes),
            str(agent.approx_total_tokens),
        )
    console.print(table)
    console.print(
        f"profile total: {report.total_bytes} bytes, ≈ {report.approx_total_tokens} tokens"
    )
    if report.top_contributors:
        console.print("top contributors:")
        for name, size in report.top_contributors:
            console.print(f"  - {name}: {size} bytes")
    if report.approximate:
        console.print("[dim]≈ tokens = bytes/4, not exact token count[/dim]")


@app.command("init")
def init(
    starter: bool = typer.Option(
        False,
        "--starter",
        help=(
            "Provision and activate the shipped basic-team profile (5 agents + 5 skills) "
            "and materialize it."
        ),
    ),
    allow_v1: bool = typer.Option(
        False, "--allow-v1", help="Install on the v1 host (per-agent permissions are ignored)."
    ),
) -> None:
    """Create the directory layout and the ``default`` profile (idempotent)."""
    paths = _paths()
    info = hostprobe.probe()
    if info.line == "v1":
        console.print(_host_warning(info))
        if not allow_v1:
            raise typer.Exit(EXIT_VALIDATION)
    if profiles.DEFAULT_PROFILE_NAME not in _profile_names(paths):
        try:
            profiles.create(paths, profiles.DEFAULT_PROFILE_NAME)
        except profiles.ProfileError as error:
            console.print(f"[red]{error.code}[/red]: {error}")
            raise typer.Exit(EXIT_VALIDATION) from error
    console.print(f"config: {paths.config}")
    console.print(f"data: {paths.data}")
    console.print(f"state: {paths.state}")

    if starter:
        _provision_starter(paths)
    console.print(f"active profile: {profiles.get_active(paths)}")


def _print_starter_pack_error() -> None:
    """Explain why ``starter`` is missing and how to point at the repo pack."""
    hint = "GAARA_PACKAGES_HOME=<repo>/packages"
    value = os.environ.get("GAARA_PACKAGES_HOME")
    root = builtin.package_root()
    if value and not Path(value).expanduser().is_dir():
        console.print(f"[red]GAARA_PACKAGES_HOME is not a directory:[/red] {value}")
        console.print(f"[dim]point it at the repo pack:[/dim] {hint}")
    elif root is None:
        console.print("[red]starter pack root not found:[/red] no bundled pack, no override")
        console.print(f"[dim]export {hint}[/dim]")
    else:
        console.print(f"[red]pack has no profiles/{INITIAL_PROFILE}.yaml:[/red] {root}")
        console.print(f"[dim]the repo pack ships it: {hint}[/dim]")


def _provision_starter(paths: Paths) -> None:
    """Provision and activate the shipped ``basic-team`` profile, materializing it.

    ``--starter`` keeps its name (docs/SPEC.md §8): the flag provisions the initial
    team, it no longer copies the legacy ``starter`` profile, which stays shipped for
    ``profile refresh starter``.

    Idempotent: re-running keeps an identical profile in place (differences are backed
    up and replaced) and re-decides each component, but an already-registered digest is
    never re-snapshotted and the host apply reports noop.
    Trust (D2): only ``builtin/*`` components are auto-approved; the audit summary from
    ``_enable`` stays visible.
    """
    shipped = _shipped_profile(INITIAL_PROFILE)
    if shipped is None:
        _print_starter_pack_error()
        raise typer.Exit(EXIT_VALIDATION)

    text = shipped.read_text(encoding="utf-8")
    initial = profiles.parse_profile(text, scope="global", path=shipped)
    target = profiles.global_profile_path(paths, INITIAL_PROFILE)
    if not (target.is_file() and target.read_text(encoding="utf-8") == text):
        _backup_profile(paths, INITIAL_PROFILE)
        with file_lock(paths.locks_dir / "profile.lock"):
            atomic_write_text(target, text)
    _record_shipped_profile(paths, INITIAL_PROFILE, shipped)
    profiles.set_active(paths, INITIAL_PROFILE)

    agents = [component_id for component_id, on in initial.agents.items() if on]
    skills = [component_id for component_id, on in initial.skills.items() if on]
    toggles = [(component_id, "agent") for component_id in agents]
    toggles += [(component_id, "skill") for component_id in skills]
    for component_id, noun in toggles:
        _enable(
            paths,
            component_id,
            yes=component_id.startswith("builtin/"),
            strict=False,
            project_root=None,
            noun=noun,
            profile=INITIAL_PROFILE,
        )

    installed = _apply_to_host(paths, None, INITIAL_PROFILE)
    console.print(
        f"[green]activated {INITIAL_PROFILE}:[/green] {len(agents)} agents + "
        f"{len(skills)} skills in profile, {installed} files installed"
    )


# Builtin skill ids renamed by the pack rename (docs/planning/2026-12-11-skills-g-prefix.md).
# Only skill ids move; agent toggles and ``models`` keys are untouched.
_RENAMED_COMPONENTS: dict[str, str] = {
    "builtin/codebase-research": "builtin/g-explorer",
    "builtin/coding-standards": "builtin/g-implementer",
    "builtin/gaara-security": "builtin/g-security",
    "builtin/verification": "builtin/g-tester",
    "builtin/test-strategy": "builtin/g-tester",
    "builtin/web-research": "builtin/g-researcher",
    "builtin/code-review": "builtin/g-reviewer",
    "builtin/debugging": "builtin/g-debugger",
    "builtin/technical-writing": "builtin/g-docs-writer",
}


def _profiles_referenced_ids(paths: Paths) -> set[str]:
    """Every component id referenced by a global profile: toggle keys + assignments."""
    referenced: set[str] = set()
    for path in sorted(profiles.profiles_dir(paths).glob("*.yaml")):
        try:
            profile = profiles.load_global(paths, path.stem)
        except profiles.ProfileError:
            continue
        referenced.update(profile.agents)
        referenced.update(profile.skills)
        for skill_ids in profile.assignments.values():
            referenced.update(skill_ids)
    return referenced


@app.command("migrate")
def migrate(
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Apply the migration (no prompt)."),
) -> None:
    """Fix the active profile in place: fold legacy ``enabled`` and rename component ids."""
    paths = _paths()
    name = _active_name(paths, profile)
    editable = _load_editable_profile(paths, name)

    legacy = {
        component.id: component
        for component in registry.list_components(paths)
        if registry.legacy_enabled(paths, component.id) is True
    }
    enabled = {
        component_id
        for mapping in (editable.agents, editable.skills)
        for component_id, is_on in mapping.items()
        if is_on
    }
    pending = sorted(set(legacy) - enabled)

    # Old skill ids still present as toggles or in any assignment list.
    referenced = set(editable.skills)
    for skill_ids in editable.assignments.values():
        referenced.update(skill_ids)
    renames = {old: new for old, new in _RENAMED_COMPONENTS.items() if old in referenced}

    # Renamed (old) ids still materialized in the host inventory. Driven by the host,
    # not the profile, so a rerun after the profile was already rewritten still cleans up.
    managed_ids = {entry.component_id for entry in opencode.load_inventory(paths).entries}
    stale_ids = sorted(old for old in _RENAMED_COMPONENTS if old in managed_ids)

    # Renamed old-id registry records no global profile references any more: stale.
    referenced_any = _profiles_referenced_ids(paths)
    orphans = sorted(
        old
        for old in _RENAMED_COMPONENTS
        if registry.load(paths, old) is not None and old not in referenced_any
    )

    if not pending and not renames and not stale_ids and not orphans:
        console.print("[green]nothing to migrate[/green]: the profile is the source of truth")
        return

    if pending:
        table = Table(title="Migrate — legacy store ``enabled``")
        table.add_column("id", no_wrap=True)
        table.add_column("kind", no_wrap=True)
        for component_id in pending:
            table.add_row(component_id, legacy[component_id].kind)
        console.print(table)

    if renames:
        rename_table = Table(title="Migrate — renamed components")
        rename_table.add_column("old id", no_wrap=True)
        rename_table.add_column("new id", no_wrap=True)
        for old, new in sorted(renames.items()):
            rename_table.add_row(old, new)
        console.print(rename_table)

    if stale_ids:
        console.print(f"would remove host artifacts: {', '.join(stale_ids)}")
    if orphans:
        console.print(f"would prune: {', '.join(orphans)}")

    if not yes:
        if not sys.stdin.isatty():
            console.print("[dim]dry-run[/dim]: pass --yes to apply (profile is backed up first)")
            return
        if not typer.confirm(
            f"Apply {len(pending) + len(renames) + len(orphans) + len(stale_ids)} "
            f"migration(s) in profile {name!r}?",
            default=False,
        ):
            console.print("aborted; nothing migrated")
            raise typer.Exit(0)

    backup = _backup_profile(paths, name)

    # Rename skill ids: move each enabled toggle to its new id (logical OR when both
    # exist), rewrite every assignment reference, then de-duplicate per agent.
    for old, new in renames.items():
        if old in editable.skills:
            was_on = editable.skills.pop(old)
            editable.skills[new] = bool(was_on) or editable.skills.get(new, False)
    for agent_id, skill_ids in list(editable.assignments.items()):
        rewritten = [renames.get(skill_id, skill_id) for skill_id in skill_ids]
        editable.assignments[agent_id] = list(dict.fromkeys(rewritten))

    for component_id in pending:
        component = legacy[component_id]
        target = editable.skills if component.kind == Kind.skill.value else editable.agents
        target[component_id] = True
    profiles.save_global(paths, editable)

    # Stripping the key is the idempotency guarantee: a rerun sees no legacy flag.
    for component in registry.list_components(paths):
        if registry.legacy_enabled(paths, component.id) is not None:
            registry.save(paths, component)

    # A renamed id was never snapshotted under its new name: snapshot/audit/approve it
    # so the following `gaara install` can materialize it (migrate never touches the host).
    effective_strict = _resolve_effective(paths, name, None).policy.strict
    for new in sorted({new for new in renames.values()}):
        if not editable.skills.get(new):
            continue
        component = registry.resolve(paths, new, None)
        if component is not None and component.digest is None:
            _enable(
                paths,
                new,
                yes=True,
                strict=effective_strict,
                project_root=None,
                noun="skill",
                profile=name,
            )

    if backup is not None:
        console.print(f"backup: {backup}")
    if renames:
        console.print(f"[green]renamed[/green] {len(renames)} component(s) in profile {name!r}")
    if pending:
        console.print(f"[green]migrated[/green] {len(pending)} component(s) into profile {name!r}")

    # Host cleanup last: the profile rewrite above is the source of truth, and the
    # inventory drives which old artifacts to prune. ``uninstall`` is a no-op when empty.
    if stale_ids:
        with file_lock(paths.locks_dir / "host.lock"):
            removed = opencode.uninstall(paths, component_ids=stale_ids)
        count = sum(1 for op in removed if op.action == "remove")
        console.print(f"removed {count} stale host artifact(s)")
        for op in removed:
            if op.action != "remove":
                console.print(
                    f"[yellow]{op.action}[/yellow]: {op.path} ({op.reason or op.component_id})"
                )

    # Registry prune last: drop renamed old-id records no profile references, then the
    # snapshot only when no surviving record shares its digest (store is deduped).
    if orphans:
        digests: list[str] = []
        for old in orphans:
            record = registry.load(paths, old)
            registry.remove(paths, old)
            if record is not None and record.digest:
                digests.append(record.digest)
        surviving = {component.digest for component in registry.list_components(paths)}
        for digest in digests:
            if digest not in surviving:
                shutil.rmtree(store_path(paths, digest), ignore_errors=True)
        console.print(f"pruned {len(orphans)} stale record(s)")


@app.command("list")
def list_components(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
) -> None:
    """List every discovered/registered component (agents and skills)."""
    paths = _paths()
    project_root = _project_root(project)
    components, issues = _merged(paths, project_root)
    enabled_ids = _enabled_ids(paths, project_root)
    if json_output:
        console.print(
            json.dumps(
                [
                    {
                        "id": component.id,
                        "kind": component.kind,
                        "scope": component.scope,
                        "lifecycle": "snapshotted" if component.digest else component.lifecycle,
                        "audit": component.audit_status,
                        "enabled": component.id in enabled_ids,
                        "category": _agent_category(paths, component),
                        "delegates_to": sorted(set(_agent_delegates(paths, component))),
                    }
                    for component in sorted(components, key=lambda item: item.id)
                ]
            ),
            soft_wrap=True,
        )
        raise typer.Exit(0)
    if not components:
        console.print(f"[dim]nenhum componente encontrado em {paths.config}[/dim]")
        _print_issues(issues)
        return
    for title, kind in (("Agentes", Kind.agent), ("Skills", Kind.skill)):
        selected = [component for component in components if component.kind == kind.value]
        if selected:
            console.print(_component_table(title, selected, enabled_ids, paths))
    _print_issues(issues)


@app.command("validate")
def validate(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    strict: bool = typer.Option(False, "--strict", help="Treat warnings as fatal."),
) -> None:
    """Validate every on-disk profile: schema, references and dependencies."""
    paths = _paths()
    project_root = _project_root(project)
    fatal = {"reference_missing", "dependency_missing", "delegates_to_missing"}
    problems = 0
    names = _profile_names(paths) or [profiles.DEFAULT_PROFILE_NAME]
    for name in names:
        try:
            effective = resolver.resolve(paths, profile=name, project_root=project_root)
        except (resolver.ResolveError, profiles.ProfileError) as error:
            console.print(f"[red]{name}:[/red] {getattr(error, 'code', 'error')}: {error}")
            problems += 1
            continue
        known = resolver.known_components(paths, project_root)
        diagnostics = list(effective.diagnostics)
        diagnostics.extend(resolver.check_dependencies(effective, known))
        if diagnostics:
            console.print(f"profile {name}:")
            _print_diagnostics(diagnostics)
        if strict:
            problems += len(diagnostics)
        else:
            problems += sum(1 for diagnostic in diagnostics if diagnostic.code in fatal)
    if problems:
        raise typer.Exit(EXIT_VALIDATION)
    console.print("[green]ok[/green]")


@skill_app.command("disable")
def skill_disable(
    component_id: str = typer.Argument(..., help="Skill id, e.g. local/minha-skill"),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
) -> None:
    """Disable a skill without deleting its package."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.skill.value, project_root)
    _disable(paths, component_id, project_root, "skill")


@skill_app.command("remove")
def skill_remove(
    component_id: str = typer.Argument(..., help="Skill id, e.g. local/minha-skill"),
    force: bool = typer.Option(False, "--force", help="Remove even if still referenced."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
) -> None:
    """Remove a skill from managed state; the source directory is never deleted."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.skill.value, project_root)
    _remove(paths, component_id, project_root, force=force, noun="skill")


@skill_app.command("assign")
def skill_assign(
    skill_id: str = typer.Argument(..., help="Skill id to assign."),
    agent_id: str = typer.Argument(..., help="Agent id to assign the skill to."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
) -> None:
    """Associate a skill to an agent in a profile. Never enables/installs the skill."""
    paths = _paths()
    skill_id = _resolve_component_id(paths, skill_id, Kind.skill.value, None)
    agent_id = _resolve_component_id(paths, agent_id, Kind.agent.value, None)
    _assign(paths, skill_id, agent_id, _active_name(paths, profile), None, assign=True)


@skill_app.command("unassign")
def skill_unassign(
    skill_id: str = typer.Argument(..., help="Skill id to unassign."),
    agent_id: str = typer.Argument(..., help="Agent id to unassign from."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
) -> None:
    """Dissociate a skill from an agent in a profile."""
    paths = _paths()
    skill_id = _resolve_component_id(paths, skill_id, Kind.skill.value, None)
    agent_id = _resolve_component_id(paths, agent_id, Kind.agent.value, None)
    _assign(paths, skill_id, agent_id, _active_name(paths, profile), None, assign=False)


@agent_app.command("disable")
def agent_disable(
    component_id: str = typer.Argument(..., help="Agent id, e.g. local/meu-agente"),
    apply: bool = typer.Option(False, "--apply", help="Also remove this agent from the host."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ agents."),
) -> None:
    """Disable an agent without deleting its package."""
    paths = _paths()
    project_root = _project_root(project)
    resolved = _resolve_component_id(paths, component_id, Kind.agent.value, project_root)
    _disable(paths, resolved, project_root, "agent")
    _warn_delegators(paths, resolved, project_root)
    if apply:
        with file_lock(paths.locks_dir / "host.lock"):
            ops = opencode.uninstall(paths, [resolved])
        for op in ops:
            suffix = f"removed: {op.path}" if op.action == "remove" else f"{op.action}: {op.path}"
            console.print(suffix)


@agent_app.command("remove")
def agent_remove(
    component_id: str = typer.Argument(..., help="Agent id, e.g. local/meu-agente"),
    force: bool = typer.Option(False, "--force", help="Remove even if still referenced."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ agents."),
) -> None:
    """Remove an agent from managed state; the source directory is never deleted."""
    paths = _paths()
    project_root = _project_root(project)
    component_id = _resolve_component_id(paths, component_id, Kind.agent.value, project_root)
    _remove(paths, component_id, project_root, force=force, noun="agent")


def _resolve_component_id(paths: Paths, ref: str, kind: str, project_root: Path | None) -> str:
    """Resolve an agent/skill reference (exact id or unique short name) or exit clearly."""
    known = resolver.known_components(paths, project_root)
    candidates = [cid for cid, component in known.items() if component.kind == kind]
    matches = registry.match_ref(ref, candidates)
    if len(matches) == 1:
        return matches[0]
    if not matches:
        console.print(f"[red]unknown {kind}:[/red] {ref}")
    else:
        console.print(f"[red]ambiguous {kind}:[/red] {ref} matches {', '.join(matches)}")
    raise typer.Exit(EXIT_USAGE)


def _prompt_agents(agent_ids: list[str]) -> list[str]:
    """Prompt (TTY only) which agent(s) to assign to; returns ``[]`` when none chosen."""
    if not agent_ids or not sys.stdin.isatty():
        return []
    console.print("Agentes disponíveis:")
    for index, agent_id in enumerate(agent_ids, 1):
        console.print(f"  {index}. {agent_id}")
    answer = typer.prompt(
        "Atribuir a quais? (números separados por vírgula; Enter = nenhum)", default=""
    )
    chosen: list[str] = []
    for token in answer.replace(",", " ").split():
        if token.isdigit() and 1 <= int(token) <= len(agent_ids):
            chosen.append(agent_ids[int(token) - 1])
    return chosen


def _agent_model_change(
    paths: Paths,
    agent_ref: str,
    model: str | None,
    profile_name: str,
    project_root: Path | None,
    *,
    apply: bool,
) -> None:
    """Set (or clear, when ``model`` is None) an agent's model override; ``apply`` installs."""
    agent_id = _resolve_component_id(paths, agent_ref, Kind.agent.value, project_root)
    if model is not None and not MODEL_PATTERN.fullmatch(model):
        console.print(f"[red]invalid model:[/red] {model} (esperado provider/model)")
        raise typer.Exit(EXIT_USAGE)
    profile = _load_editable_profile(paths, profile_name)
    if model is None:
        existed = profile.models.pop(agent_id, None) is not None
        console.print(
            f"[green]reset[/green] {agent_id} → padrão do perfil/host"
            + ("" if existed else " [dim](não havia override)[/dim]")
        )
    else:
        profile.models[agent_id] = model
        console.print(f"[green]set[/green] {agent_id} → {model}")
    profiles.save_global(paths, profile)
    if apply:
        _apply_to_host(paths, project_root, profile_name)


def _agent_skills_change(
    paths: Paths,
    agent_ref: str,
    skill_refs: list[str],
    profile_name: str,
    project_root: Path | None,
    *,
    assign: bool,
    apply: bool,
    yes: bool,
    strict: bool,
) -> None:
    """Assign/unassign skills for one agent; with ``apply`` also enable and install."""
    agent_id = _resolve_component_id(paths, agent_ref, Kind.agent.value, project_root)
    skill_ids = [
        _resolve_component_id(paths, ref, Kind.skill.value, project_root) for ref in skill_refs
    ]
    for skill_id in skill_ids:
        _assign(paths, skill_id, agent_id, profile_name, project_root, assign=assign)

    if not apply:
        nxt = "materialize" if assign else "remove from the host"
        console.print(f"[dim]next:[/dim] `gaara install` to {nxt}, or re-run with --apply")
        return

    if assign:
        for skill_id in skill_ids:
            effective = _resolve_effective(paths, profile_name, project_root)
            if effective.skills.get(skill_id, False):
                continue
            _enable(
                paths,
                skill_id,
                yes=yes,
                strict=strict or effective.policy.strict,
                project_root=project_root,
                noun="skill",
                profile=profile_name,
            )
    else:
        effective = _resolve_effective(paths, profile_name, project_root)
        assigned = {sid for skills in effective.assignments.values() for sid in skills}
        profile = _load_editable_profile(paths, profile_name)
        changed = False
        for skill_id in skill_ids:
            if skill_id in assigned:
                continue
            if profile.skills.pop(skill_id, None) is not None:
                changed = True
                console.print(f"[green]desabilitada[/green] {skill_id} (sem atribuição)")
        if changed:
            profiles.save_global(paths, profile)
    _apply_to_host(paths, project_root, profile_name)
    console.print(
        "[green]applied[/green] "
        + ("assigned, enabled and installed" if assign else "unassigned and installed")
    )


@skills_app.command("list")
def agent_skills_list(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    json_output: bool = typer.Option(False, "--json", help="Machine-readable output."),
) -> None:
    """Show an agent's assigned and candidate skills, plus what is missing."""
    paths = _paths()
    project_root = _project_root(project)
    agent_id = _resolve_component_id(paths, agent, Kind.agent.value, project_root)
    profile_name = _active_name(paths, profile)
    if json_output:
        console.print(
            json.dumps(_agent_skills_json(paths, agent_id, profile_name, project_root)),
            soft_wrap=True,
        )
        raise typer.Exit(0)
    _list_agent_skills(paths, agent_id, profile_name, project_root)


@skills_app.command("add")
def agent_skills_add(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    skills: list[str] = typer.Argument(..., help="Skill id(s) or short name(s)."),
    apply: bool = typer.Option(False, "--apply", help="Also enable and install (one command)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the audit prompt (--apply)."),
    strict: bool = typer.Option(False, "--strict", help="Strict audit thresholds (--apply)."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Assign skill(s) to an agent; with --apply also enable and materialize to the host."""
    paths = _paths()
    project_root = _project_root(project)
    _agent_skills_change(
        paths,
        agent,
        skills,
        _active_name(paths, profile),
        project_root,
        assign=True,
        apply=apply,
        yes=yes,
        strict=strict,
    )


@skills_app.command("remove")
def agent_skills_remove(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    skills: list[str] = typer.Argument(..., help="Skill id(s) or short name(s)."),
    apply: bool = typer.Option(False, "--apply", help="Also remove from the host now."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Unassign skill(s) from an agent (the source is never deleted)."""
    paths = _paths()
    project_root = _project_root(project)
    _agent_skills_change(
        paths,
        agent,
        skills,
        _active_name(paths, profile),
        project_root,
        assign=False,
        apply=apply,
        yes=False,
        strict=False,
    )


@model_app.command("set")
def agent_model_set(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    model: str = typer.Argument(..., help="provider/model, e.g. provider/model."),
    apply: bool = typer.Option(False, "--apply", help="Also install (materialize) now."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Set an agent's model override in the active profile (install with --apply)."""
    paths = _paths()
    _agent_model_change(
        paths, agent, model, _active_name(paths, profile), _project_root(project), apply=apply
    )


@model_app.command("reset")
def agent_model_reset(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    apply: bool = typer.Option(False, "--apply", help="Also install (materialize) now."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Clear an agent's model override, reverting to the profile/host default."""
    paths = _paths()
    _agent_model_change(
        paths, agent, None, _active_name(paths, profile), _project_root(project), apply=apply
    )


@profile_app.command("create")
def profile_create(name: str = typer.Argument(..., help="New profile name.")) -> None:
    """Create a new global profile."""
    paths = _paths()
    if name in _profile_names(paths):
        console.print(f"[red]profile already exists:[/red] {name}")
        raise typer.Exit(EXIT_VALIDATION)
    try:
        profiles.create(paths, name)
    except profiles.ProfileError as error:
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error
    console.print(f"[green]created[/green] {name}")


@profile_app.command("use")
def profile_use(name: str = typer.Argument(..., help="Profile name to activate.")) -> None:
    """Set the active global profile."""
    paths = _paths()
    if name != profiles.DEFAULT_PROFILE_NAME and name not in _profile_names(paths):
        available = ", ".join(_profile_names(paths)) or "none"
        console.print(f"[red]profile not found:[/red] {name} (available: {available})")
        raise typer.Exit(EXIT_USAGE)
    profiles.set_active(paths, name)
    console.print(f"[green]active profile:[/green] {name}")


@profile_app.command("refresh")
def profile_refresh(
    name: str = typer.Argument(..., help="Shipped profile name (e.g. starter)."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Replace the user file (no prompt)."),
) -> None:
    """Replace the global profile with the shipped pack copy (dry-run by default)."""
    paths = _paths()
    shipped = _shipped_profile(name)
    if shipped is None:
        console.print(f"[red]no shipped profile:[/red] {name}")
        raise typer.Exit(EXIT_USAGE)

    target = profiles.global_profile_path(paths, name)
    shipped_text = shipped.read_text(encoding="utf-8")
    if target.is_file() and _profile_content_matches(target, shipped):
        _record_shipped_profile(paths, name, shipped)
        console.print(f"[green]already up to date[/green] {name}")
        return

    console.print(f"[yellow]profile differs[/yellow] {name}: {target} vs shipped {shipped}")
    if not yes:
        if not sys.stdin.isatty():
            console.print("[dim]dry-run[/dim]: pass --yes to back up and replace")
            return
        if not typer.confirm(f"Replace {target} with the shipped profile?", default=False):
            console.print("aborted; profile unchanged")
            raise typer.Exit(0)

    backup = _backup_profile(paths, name)
    with file_lock(paths.locks_dir / "profile.lock"):
        atomic_write_text(target, shipped_text)
    _record_shipped_profile(paths, name, shipped)
    if backup is not None:
        console.print(f"backup: {backup}")
    console.print(f"[green]refreshed[/green] {name}")


@team_app.command("list")
def team_list(
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
    show_all: bool = typer.Option(False, "--all", help="Include the legacy starter preset."),
) -> None:
    """List shipped team presets (copyable profile templates)."""
    presets = _shipped_presets()
    if not show_all:
        presets = [(name, path) for name, path in presets if name != LEGACY_PROFILE]
    if not presets:
        if json_output:
            console.print("[]", soft_wrap=True)
        else:
            console.print("[dim]nenhum preset de equipe encontrado[/dim]")
        return

    rows: list[tuple[str, str, str | None, list[str], list[str]]] = []
    for preset_name, preset_path in presets:
        profile = _parse_preset(preset_path)
        description = profile.description or "(sem descrição)"
        agents = sorted(cid for cid, on in profile.agents.items() if on)
        skills = sorted(cid for cid, on in profile.skills.items() if on)
        rows.append((preset_name, description, profile.category, agents, skills))

    if json_output:
        items = []
        for preset_name, description, category, agents, skills in rows:
            item: dict[str, object] = {
                "name": preset_name,
                "description": description,
                "category": category,
                "agents": agents,
                "skills": skills,
                "count": len(agents),
            }
            if preset_name == LEGACY_PROFILE:
                item["legacy"] = True
            items.append(item)
        console.print(json.dumps(items), soft_wrap=True)
        raise typer.Exit(0)

    table = Table(title="Team presets")
    table.add_column("name", no_wrap=True)
    table.add_column("category", no_wrap=True)
    table.add_column("description")
    for preset_name, description, category, _, _ in rows:
        label = f"{preset_name} *" if preset_name == INITIAL_PROFILE else preset_name
        if preset_name == LEGACY_PROFILE:
            description = f"{description} (legado)"
        table.add_row(label, category or "(sem categoria)", description)
    console.print(table)
    console.print("[dim]* = perfil inicial (`gaara init --starter`)[/dim]")


@team_app.command("show")
def team_show(
    preset: str = typer.Argument(..., help="Shipped preset name (e.g. development-team)."),
) -> None:
    """Show a team preset's objective, agents, categories and skills."""
    paths = _paths()
    preset_path = _shipped_profile(preset)
    if preset_path is None:
        available = ", ".join(name for name, _ in _shipped_presets()) or "none"
        console.print(f"[red]preset not found:[/red] {preset} (available: {available})")
        raise typer.Exit(EXIT_USAGE)

    profile = _parse_preset(preset_path)
    description = profile.description or "(sem descrição)"
    console.print(f"preset: {profile.name}")
    console.print(f"category: {profile.category or '(sem categoria)'}")
    console.print(f"description: {description}")

    table = Table(title="Agentes")
    table.add_column("agent", no_wrap=True)
    table.add_column("category", no_wrap=True)
    table.add_column("skills")
    for agent_id in sorted(profile.agents):
        component = registry.resolve(paths, agent_id, None)
        category = _agent_category(paths, component) if component is not None else None
        assigned = profile.assignments.get(agent_id, [])
        table.add_row(agent_id, category or "community", ", ".join(assigned) or "-")
    console.print(table)

    skills = sorted(profile.skills)
    console.print(f"skills ({len(skills)}): {', '.join(skills) if skills else '-'}")
    if profile.assignments:
        assignments = Table(title="Atribuições")
        assignments.add_column("agent", no_wrap=True)
        assignments.add_column("skills")
        for agent_id in sorted(profile.assignments):
            assignments.add_row(agent_id, ", ".join(profile.assignments[agent_id]) or "-")
        console.print(assignments)
    else:
        console.print("[dim]sem atribuições[/dim]")


def _preset_plan(paths: Paths, preset_path: Path) -> tuple[profiles.Profile, list[str], list[str]]:
    """Parse a shipped preset, validate its references; returns (profile, agents, skills)."""
    profile = _parse_preset(preset_path)
    known = resolver.known_components(paths, None)
    referenced = set(profile.agents) | set(profile.skills) | set(profile.assignments)
    for assigned in profile.assignments.values():
        referenced.update(assigned)
    referenced.update(profile.models)
    unknown = sorted(component_id for component_id in referenced if component_id not in known)
    if unknown:
        console.print(f"[red]preset references unknown components:[/red] {', '.join(unknown)}")
        raise typer.Exit(EXIT_VALIDATION)
    agents = sorted(component_id for component_id, on in profile.agents.items() if on)
    skills = sorted(component_id for component_id, on in profile.skills.items() if on)
    return profile, agents, skills


def _write_preset(
    paths: Paths,
    preset: str,
    preset_path: Path,
    name: str,
    profile: profiles.Profile,
    agents: list[str],
    skills: list[str],
) -> None:
    """Write ``name`` from a shipped preset and snapshot its builtin components.

    Verbatim copy when the names match (``team use``), yaml round-trip with the name
    replaced otherwise (``team apply``). Never overwrites: the caller checks first.
    """
    target = profiles.global_profile_path(paths, name)
    text = preset_path.read_text(encoding="utf-8")
    if name != preset:
        raw = yaml.safe_load(text)
        raw["profile"]["name"] = name
        text = yaml.safe_dump(raw, sort_keys=False, allow_unicode=True)
    with file_lock(paths.locks_dir / "profile.lock"):
        atomic_write_text(target, text)
    if _shipped_profile(name) is not None:
        _record_shipped_profile(paths, name, preset_path)

    for component_id in agents:
        if component_id.startswith("builtin/"):
            _enable(
                paths,
                component_id,
                yes=True,
                strict=profile.policy.strict,
                project_root=None,
                noun="agent",
                profile=name,
            )
    for component_id in skills:
        if component_id.startswith("builtin/"):
            _enable(
                paths,
                component_id,
                yes=True,
                strict=profile.policy.strict,
                project_root=None,
                noun="skill",
                profile=name,
            )


@team_app.command("apply")
def team_apply(
    preset: str = typer.Argument(..., help="Shipped preset name (e.g. development-team)."),
    name: str = typer.Option(..., "--name", help="New global profile name (slug)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the summary without writing."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Create the profile without prompting."),
) -> None:
    """Copy a team preset into a new global profile (never overwrites)."""
    paths = _paths()
    preset_path = _shipped_profile(preset)
    if preset_path is None:
        available = ", ".join(name for name, _ in _shipped_presets()) or "none"
        console.print(f"[red]preset not found:[/red] {preset} (available: {available})")
        raise typer.Exit(EXIT_USAGE)

    try:
        profiles._validate_name(name)
    except profiles.ProfileError as error:
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_USAGE) from error

    target = profiles.global_profile_path(paths, name)
    if (
        name in _profile_names(paths)
        or target.exists()
        or profiles._name_collides_case_insensitively(paths, name)
    ):
        console.print(f"[red]profile already exists:[/red] {name}")
        raise typer.Exit(EXIT_CONFLICT)

    profile, agents, skills = _preset_plan(paths, preset_path)
    summary = (
        f"will create profile {name} from preset {preset} with {len(agents)} agents/"
        f"{len(skills)} skills at {target}"
    )
    if dry_run:
        console.print(f"[yellow]dry-run[/yellow]: {summary}")
        return
    if not yes:
        console.print(summary)
        if not sys.stdin.isatty():
            console.print("[dim]pass --yes to create[/dim]")
            return
        if not typer.confirm(f"Create profile {name} from preset {preset}?", default=False):
            console.print("aborted; nothing created")
            raise typer.Exit(0)

    _write_preset(paths, preset, preset_path, name, profile, agents, skills)
    console.print(f"[green]created[/green] profile {name} from preset {preset}")
    console.print(f"[dim]next:[/dim] `gaara profile use {name}` then `gaara install`")


@team_app.command("use")
def team_use(
    preset: str = typer.Argument(..., help="Shipped preset name (e.g. development-team)."),
) -> None:
    """Create the profile named after a preset (if absent) and activate it."""
    paths = _paths()
    preset_path = _shipped_profile(preset)
    if preset_path is None:
        available = ", ".join(name for name, _ in _shipped_presets()) or "none"
        console.print(f"[red]preset not found:[/red] {preset} (available: {available})")
        raise typer.Exit(EXIT_USAGE)

    try:
        profiles._validate_name(preset)
    except profiles.ProfileError as error:
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error

    target = profiles.global_profile_path(paths, preset)
    if preset in _profile_names(paths) or target.exists():
        # Never overwrite: an existing profile keeps its customizations (§5.5).
        profiles.set_active(paths, preset)
        console.print(f"[green]active profile:[/green] {preset}")
        return
    if profiles._name_collides_case_insensitively(paths, preset):
        console.print(f"[red]profile already exists:[/red] {preset}")
        raise typer.Exit(EXIT_CONFLICT)

    profile, agents, skills = _preset_plan(paths, preset_path)
    _write_preset(paths, preset, preset_path, preset, profile, agents, skills)
    profiles.set_active(paths, preset)
    console.print(
        f"[green]created[/green] {preset} from {preset}: {len(agents)} agents/{len(skills)} skills"
    )
    console.print(f"[green]active profile:[/green] {preset}")


@team_app.command("save")
def team_save(
    name: str = typer.Argument(..., help="New global profile name (slug)."),
    description: str | None = typer.Option(
        None, "--description", "-d", help="Description for the saved profile."
    ),
) -> None:
    """Copy the active profile into a new global profile (never overwrites).

    The source profile is left untouched and the new profile is not activated;
    run `gaara profile use <name>` to switch to it.
    """
    paths = _paths()
    try:
        profiles._validate_name(name)
    except profiles.ProfileError as error:
        console.print(f"[red]invalid profile name:[/red] {name}")
        raise typer.Exit(EXIT_VALIDATION) from error

    target = profiles.global_profile_path(paths, name)
    if (
        name in _profile_names(paths)
        or target.exists()
        or profiles._name_collides_case_insensitively(paths, name)
    ):
        console.print(f"[red]profile already exists:[/red] {name}")
        raise typer.Exit(EXIT_CONFLICT)

    active = _active_name(paths, None)
    source = _load_editable_profile(paths, active)
    saved = replace(
        source,
        name=name,
        description=source.description if description is None else description,
        path=None,
    )
    try:
        profiles.save_global(paths, saved)
    except profiles.ProfileError as error:
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error
    except ValidationError as error:
        console.print(f"[red]invalid profile:[/red] {name}")
        raise typer.Exit(EXIT_VALIDATION) from error

    agents = sum(1 for on in saved.agents.values() if on)
    skills = sum(1 for on in saved.skills.values() if on)
    console.print(f"[green]saved[/green] {name} from {active}: {agents} agents/{skills} skills")
    console.print(f"[dim]next:[/dim] `gaara profile use {name}`")


def _apply_to_host(paths: Paths, project_root: Path | None, name: str) -> int:
    """Materialize the effective profile into the host (shared by ``install`` and --apply).

    Returns the number of components written this run (creates/updates); ``noop`` ops
    are not counted, so a second identical run reports 0.
    """
    desired = _desired_state(paths, name, project_root)
    # Serialize the whole host mutation; ``doctor``/a second ``install`` must not observe
    # a half-written inventory (F-P5-4).
    with file_lock(paths.locks_dir / "host.lock"):
        plan = opencode.plan(paths, desired)
        _exit_on_conflict(plan)
        applied = opencode.apply(paths, plan, desired)
        _print_plan(applied)
        console.print(_CONFIDENTIALITY_NOTE)

        if project_root is not None:
            lock = lockfile.build(paths, profile=name, desired=desired)
            path = lockfile.write(project_root, lock)
            console.print(f"lockfile: {path}")

        return sum(1 for op in applied.ops if op.action not in ("noop", "conflict"))


def _host_warning(info: hostprobe.HostProbe) -> str:
    """Yellow one-liner warning for a non-v2 (or unknown) host; empty when v2."""
    if not info.path:
        return "[yellow]host: unknown (opencode not found — set GAARA_OPENCODE_BIN)[/yellow]"
    label = info.version or info.line
    return (
        f"[yellow]host: opencode {label} ({info.line}) — v1 ignores permissions; "
        "upgrade to @opencode/cli (v2)[/yellow]"
    )


@app.command("install")
def install(
    host: str = typer.Option("opencode", help="Target host (only 'opencode' in the MVP)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the plan without writing."),
    project: str | None = typer.Option(None, help="Project root; writes gaara.lock there."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    require_v2: bool = typer.Option(
        False, "--require-v2", help="Abort if the host is not the v2 line (@opencode/cli)."
    ),
    allow_v1: bool = typer.Option(
        False, "--allow-v1", help="Install on the v1 host (per-agent permissions are ignored)."
    ),
) -> None:
    """Materialize enabled, approved skills and agents into the host."""
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)

    info = hostprobe.probe()
    if not info.supported:
        console.print(_host_warning(info))
        if require_v2 or (info.line == "v1" and not allow_v1):
            raise typer.Exit(EXIT_VALIDATION)

    paths = _paths()
    project_root = _project_root(project)
    name = _active_name(paths, profile)
    desired = _desired_state(paths, name, project_root)

    if dry_run:
        plan = opencode.plan(paths, desired)
        _exit_on_conflict(plan)
        _print_plan(plan, prefix="would ")
        return

    _apply_to_host(paths, project_root, name)


@app.command("uninstall")
def uninstall(
    host: str = typer.Option("opencode", help="Target host (only 'opencode' in the MVP)."),
    project: str | None = typer.Option(None, help="Project root (reserved)."),
) -> None:
    """Remove GAARA-managed artifacts from the host."""
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)

    del project  # ponytail: reserved; uninstall is host-global in the MVP.
    paths = _paths()
    with file_lock(paths.locks_dir / "host.lock"):
        ops = opencode.uninstall(paths)
    if not ops:
        console.print("[dim]nothing to uninstall[/dim]")
        return
    for op in ops:
        if op.action == "remove":
            console.print(f"removed: {op.path}")
        else:
            console.print(
                f"[yellow]{op.action}[/yellow]: {op.path} ({op.reason or op.component_id})"
            )


@app.command("doctor")
def doctor(
    host: str = typer.Option("opencode", help="Target host to inspect."),
    context: bool = typer.Option(False, "--context", help="Estimate per-agent context cost."),
    profile: str | None = typer.Option(None, "--profile", help="Profile to resolve."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    show_all: bool = typer.Option(False, "--all", help="Include components with no drift."),
    verbose: bool = typer.Option(
        False, "--verbose", "--files", help="List per-file drift instead of per-component."
    ),
    require_v2: bool = typer.Option(
        False, "--require-v2", help="Exit non-zero if the host is not the v2 line (@opencode/cli)."
    ),
) -> None:
    """Validate store integrity, managed files and the host directory."""
    paths = _paths()
    project_root = _project_root(project)
    name = _active_name(paths, profile)
    problems = 0
    deduction = 0
    divergences: list[str] = []

    # Best-effort host probe: a v1 host counts as a problem (permissions ignored).
    info = hostprobe.probe()
    if require_v2 and not info.supported:
        console.print(_host_warning(info))
        raise typer.Exit(EXIT_VALIDATION)
    if info.line == "v1":
        deduction += _DOCTOR_WEIGHTS["host_v1"]
        divergences.append(
            "host: opencode v1 ignores per-agent permissions — upgrade to the v2 line "
            "(@opencode/cli); `install`/`init` require --allow-v1 to proceed"
        )

    if context:
        _doctor_context(paths, name, project_root)

    snapshot_rows: list[tuple[str, str, str]] = []
    for component in registry.list_components(paths):
        if not component.digest:
            continue
        try:
            revalidate(paths, component.digest)
            state = "ok"
        except SnapshotError as error:
            state = error.code
            problems += 1
            deduction += _DOCTOR_WEIGHTS["snapshot_corrupt"]
        snapshot_rows.append((component.id, _short(component.digest), _state_label(state)))

    effective = _resolve_effective(paths, name, project_root)
    enabled = {
        "agent": {cid for cid, on in effective.agents.items() if on},
        "skill": {cid for cid, on in effective.skills.items() if on},
    }

    # B6: enabled in the profile but the store has no snapshot → not installable.
    for kind, ids in enabled.items():
        for component_id in sorted(ids):
            record = registry.load(paths, component_id)
            if record is None or not record.digest:
                deduction += _DOCTOR_WEIGHTS["enabled_not_snapshotted"]
                if record is None:
                    hint = (
                        "not in the store; re-import with "
                        f"`gaara {kind} add <path>` or remove the entry from the profile"
                    )
                else:
                    hint = f"run `gaara {kind} enable {component_id}`"
                divergences.append(
                    f"{component_id}: enabled in profile but not snapshotted — {hint}"
                )

    # B6: a global profile named like a shipped pack profile but modified → stale.
    # Intentional customization (adds on top of the shipped pack which itself is
    # unchanged since init/refresh) is informational, not a problem. A shipped pack that
    # moved on (digest changed) or a removal/change of a shipped default still diverges.
    for profile_name in _profile_names(paths):
        shipped = _shipped_profile(profile_name)
        if shipped is None:
            continue
        # Legacy profile only matters while active: an inactive starter left behind
        # by an older install must not warn or penalize the active team.
        if profile_name == LEGACY_PROFILE and profile_name != name:
            continue
        target = profiles.global_profile_path(paths, profile_name)
        if target.is_file() and _profile_content_matches(target, shipped):
            continue
        recorded = _recorded_shipped_digest(paths, profile_name)
        if (
            recorded is not None
            and recorded == _shipped_digest(shipped)
            and _profile_customizes_shipped(target, shipped)
        ):
            console.print(
                f"[dim]{profile_name}: perfil customizado (sem problema)[/dim]", soft_wrap=True
            )
            continue
        divergences.append(
            f"{profile_name}: global profile content differs from the shipped pack "
            f"— `gaara profile refresh {profile_name}` replaces it and DISCARDS local "
            "customizations (a backup is kept)"
        )
        deduction += _DOCTOR_WEIGHTS["profile_divergent"]

    drift: list[opencode.Drift] = []
    aggregated: list[dict] = []
    off: list[dict] = []
    materialization_pending = False
    if host == "opencode":
        legacy = opencode_config_dir() / "skills" / "gaara"
        if legacy.is_symlink():
            console.print(
                f"[yellow]symlink legado não gerenciado[/yellow]: {legacy} -> "
                f"{legacy.resolve()} (remova manualmente após migrar para `builtin/g-security`)"
            )
        drift = opencode.inspect(paths)
        aggregated = _aggregate_drift(paths, drift) if drift else []
        off = [item for item in aggregated if item["state"] != "ok"]
        problems += len(off)
        deduction += sum(_DOCTOR_WEIGHTS[_DRIFT_WEIGHT_KEY[item["state"]]] for item in off)

        # Materialization: compare the content the profile renders against the host, both
        # directions (extra grant/materialized artifact AND missing grant). Catches
        # profile-only writes (assignments/models) that never reached the host. Skip
        # components the inventory drift already flagged to avoid double-counting.
        inspect_off = {row.component_id for row in drift if row.state != "ok"}
        host_plan = None
        plan_error = ""
        try:
            desired = _desired_state(paths, name, project_root)
            host_plan = opencode.plan(paths, desired)
        except (opencode.AdapterError, SnapshotError) as error:
            plan_error = str(error)
        if host_plan is None:
            deduction += _DOCTOR_WEIGHTS["host_missing"]
            materialization_pending = True
            divergences.append(f"host materialization unknown ({plan_error}) — run `gaara install`")
        else:
            seen: set[str] = set()
            for op in host_plan.ops:
                if op.action == "noop" or op.component_id in inspect_off or op.component_id in seen:
                    continue
                seen.add(op.component_id)
                materialization_pending = True
                if op.action in ("create", "update"):
                    deduction += _DOCTOR_WEIGHTS["enabled_not_hosted"]
                    divergences.append(
                        f"{op.component_id}: expected content from the profile is not "
                        "materialized in the host — run `gaara install`"
                    )
                elif op.action == "remove":
                    deduction += _DOCTOR_WEIGHTS["hosted_not_enabled"]
                    divergences.append(
                        f"{op.component_id}: still materialized in the host but no longer "
                        "in the profile — run `gaara install`"
                    )
                else:  # conflict
                    deduction += _DOCTOR_WEIGHTS["host_modified"]
                    divergences.append(
                        f"{op.component_id}: host file conflicts with the profile "
                        f"({op.reason or 'modified'}) — resolve it, then run `gaara install`"
                    )

    if divergences:
        problems += len(divergences)

    score = _health_score(deduction)
    console.print(f"saúde: {score}/100 ({_health_band(score)}) · {problems} problemas")

    table = Table(title="Snapshots")
    table.add_column("componente")
    table.add_column("digest")
    table.add_column("estado")
    for row in snapshot_rows:
        table.add_row(*row)
    console.print(table)

    if host == "opencode":
        if not drift:
            console.print("[dim]nenhum arquivo gerenciado no host[/dim]")
        elif verbose:
            table = Table(title="Drift do host")
            for column in ("componente", "tipo", "estado", "arquivo"):
                table.add_column(column)
            for row in drift:
                table.add_row(
                    row.component_id,
                    row.kind,
                    _state_label(row.state),
                    _host_path(Path(row.path)),
                )
            console.print(table)
        else:
            selected = aggregated if show_all else off
            if not selected:
                if materialization_pending:
                    console.print(
                        "drift do host: divergência de materialização — ver divergências abaixo"
                    )
                else:
                    console.print("drift do host: nada divergente")
            else:
                table = Table(title="Drift do host")
                for column in ("componente", "tipo", "estado", "arquivos", "detalhe"):
                    table.add_column(column)
                for item in selected:
                    table.add_row(
                        item["component_id"],
                        item["kind"],
                        _state_label(item["state"]),
                        str(item["files"]),
                        item["detail"] if item["state"] != "ok" else "",
                    )
                console.print(table)
        console.print(_CONFIDENTIALITY_NOTE)
    else:
        console.print(f"[yellow]host não suportado:[/yellow] {host}")

    if divergences:
        console.print("[yellow]divergências[/yellow]:")
        for message in divergences:
            console.print(f"  - {message}", soft_wrap=True)

    console.print(f"config do opencode: {opencode_config_dir()}")
    if not opencode_config_dir().is_dir():
        console.print("[yellow]diretório de config do host não encontrado[/yellow]")

    if info.supported:
        console.print(f"host: opencode {info.version} ({info.line})")
    else:
        console.print(_host_warning(info))

    console.print(f"problemas: {problems}")
    raise typer.Exit(0)


def _humanize_tokens(value: int) -> str:
    for threshold, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "k")):
        if abs(value) >= threshold:
            return f"{value / threshold:.1f}".rstrip("0").rstrip(".") + suffix
    return str(value)


def _output_total(group: usage.Aggregate) -> int:
    """Tokens generated by the model: ``output`` plus ``reasoning`` folded in."""
    return group.output + group.reasoning


def _usage_dict(group: usage.Aggregate, *, with_key: bool = True) -> dict:
    payload = {
        "msgs": group.msgs,
        "input": group.input,
        "output": group.output,
        "reasoning": group.reasoning,
        "output_total": _output_total(group),
        "cache": group.cache_total,
        "cache_read": group.cache_read,
        "cache_write": group.cache_write,
        "new": group.new_tokens,
        "total": group.total_tokens,
        "cost": group.cost,
    }
    if group.id is not None:
        payload["id"] = group.id
    return {"key": group.key, **payload} if with_key else payload


def _usage_total(groups: list[usage.Aggregate]) -> usage.Aggregate:
    return usage.Aggregate(
        key="TOTAL",
        msgs=sum(group.msgs for group in groups),
        input=sum(group.input for group in groups),
        output=sum(group.output for group in groups),
        reasoning=sum(group.reasoning for group in groups),
        cache_read=sum(group.cache_read for group in groups),
        cache_write=sum(group.cache_write for group in groups),
        cost=sum(group.cost for group in groups),
    )


@app.command("usage")
def usage_cmd(
    host: str = typer.Option("opencode", help="Source host (only 'opencode' in the MVP)."),
    by: str = typer.Option(
        "agent",
        "--by",
        help="Group by agent|model|day|session. Columns: input / output(=output+reasoning) "
        "/ cache(=read+write) / total / cost; --limit caps table rows.",
    ),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
    limit: int = typer.Option(20, "--limit", help="Max rows in the table (JSON shows all)."),
    db: str | None = typer.Option(
        None, "--db", help="Path to opencode.db (default: host data dir)."
    ),
    all_agents: bool = typer.Option(
        False, "--all", help="Inclui todos os agentes do DB, não só os gerenciados pelo GAARA."
    ),
) -> None:
    """Report token usage and cost from the local OpenCode DB (read-only).

    Groups: ``--by agent|model|day|session``. Columns: ``input``,
    ``output`` (= output + reasoning), ``cache`` (= cache read + write),
    ``total`` and ``cost$``; ``--limit`` caps the table rows (JSON shows all).
    """
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)

    db_path = Path(db).expanduser() if db else usage.opencode_db_path()
    try:
        groups = usage.aggregate(db_path, by, only_managed=not all_agents)
    except usage.UsageError as error:
        if error.code in {"no_db", "unreadable"}:
            console.print(f"[dim]no OpenCode usage data at {db_path}[/dim]")
            raise typer.Exit(0) from error
        console.print(f"[red]{error.code}[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error

    total = _usage_total(groups)
    if json_output:
        print(
            json.dumps(
                {
                    "by": by,
                    "only_managed": not all_agents,
                    "db": str(db_path),
                    "groups": [_usage_dict(group) for group in groups],
                    "total": _usage_dict(total, with_key=False),
                },
                indent=2,
            )
        )
        return

    if not groups:
        console.print(f"[dim]no assistant usage in {db_path}[/dim]")
        return

    # Narrow terminals: only ``group`` may shrink/truncate; the numeric columns are
    # ``no_wrap`` so their values stay full (never ellipsized). ``expand`` + ``ratio``
    # on ``group`` make rich shrink the label first instead of the numbers.
    table = Table(title=f"Usage — {by}", expand=True)
    table.add_column("group", no_wrap=True, overflow="ellipsis", ratio=1)
    for column in ("msgs", "input", "output", "cache", "total", "cost$"):
        table.add_column(column, no_wrap=True, justify="right")
    for group in groups[:limit]:
        table.add_row(
            group.key,
            str(group.msgs),
            _humanize_tokens(group.input),
            _humanize_tokens(_output_total(group)),
            _humanize_tokens(group.cache_total),
            _humanize_tokens(group.total_tokens),
            f"{group.cost:.4f}",
        )
    table.add_row(
        "TOTAL",
        str(total.msgs),
        _humanize_tokens(total.input),
        _humanize_tokens(_output_total(total)),
        _humanize_tokens(total.cache_total),
        _humanize_tokens(total.total_tokens),
        f"{total.cost:.4f}",
    )
    console.print(table)
    if len(groups) > limit:
        console.print(f"[dim]… {len(groups) - limit} mais (use --limit)[/dim]")
    if not all_agents:
        console.print("[dim]apenas agentes gerenciados pelo GAARA; use --all para todos.[/dim]")


def main() -> None:
    """Console-script entrypoint."""
    # Windows consoles default to cp1252; rich output uses arrows/box-drawing.
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError, OSError):
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    app()


if __name__ == "__main__":
    main()


@plugin_app.command("install")
def plugin_install(
    host: str = typer.Option("opencode", help="Target host (only 'opencode' in the MVP)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the plan without writing."),
) -> None:
    """Copy the GAARA panel plugin and register it in the host ``cli.json``."""
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)
    paths = _paths()
    try:
        ops = hostplugin.install(paths, config_dir=opencode_config_dir(), dry_run=dry_run)
    except RuntimeError as error:
        console.print(f"[red]plugin install failed[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error
    prefix = "[dim]would [/dim]" if dry_run else ""
    for op in ops:
        console.print(f"{prefix}{op}")
    if not dry_run:
        console.print("[green]ok[/green] OpenCode reloads config automatically (or run /reload)")


@plugin_app.command("uninstall")
def plugin_uninstall(
    host: str = typer.Option("opencode", help="Target host (only 'opencode' in the MVP)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the plan without writing."),
) -> None:
    """Remove the GAARA panel plugin and its host config entry."""
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)
    paths = _paths()
    try:
        ops = hostplugin.uninstall(paths, config_dir=opencode_config_dir(), dry_run=dry_run)
    except RuntimeError as error:
        console.print(f"[red]plugin uninstall failed[/red]: {error}")
        raise typer.Exit(EXIT_VALIDATION) from error
    prefix = "[dim]would [/dim]" if dry_run else ""
    for op in ops:
        console.print(f"{prefix}{op}")
