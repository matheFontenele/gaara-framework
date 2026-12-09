"""GAARA CLI — Phase 0C/1/2 surface.

Commands: ``skill``, ``agent``, ``project``, ``profile``, ``install`` and ``doctor``.
Exit codes follow docs/ARCHITECTURE.md §6.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import NoReturn

import typer
from rich.console import Console
from rich.table import Table

from gaara import discovery, manifest, profiles, registry, resolver, security, trust
from gaara.adapters import opencode
from gaara.manifest import ManifestError
from gaara.models import Kind
from gaara.paths import Paths, opencode_config_dir
from gaara.registry import Component
from gaara.store import SnapshotError, revalidate, snapshot

app = typer.Typer(
    help="GAARA Framework — local-first agent & skill manager (MVP, Linux).",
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
app.add_typer(skill_app, name="skill")
app.add_typer(agent_app, name="agent")
app.add_typer(project_app, name="project")
app.add_typer(profile_app, name="profile")

console = Console()

EXIT_USAGE = 1
EXIT_VALIDATION = 2
EXIT_SECURITY = 3
EXIT_INTEGRITY = 4
EXIT_CONFLICT = 5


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
    paths: Paths, name: str, project_root: Path | None
) -> resolver.EffectiveProfile:
    try:
        return resolver.resolve(paths, profile=name, project_root=project_root)
    except (resolver.ResolveError, profiles.ProfileError) as error:
        _fail_profile(paths, name, error)


def _profile_names(paths: Paths) -> list[str]:
    return [getattr(name, "name", name) for name in profiles.list_global(paths)]


def _print_bool_map(title: str, mapping: dict[str, bool]) -> None:
    if not mapping:
        console.print(f"[dim]no {title.lower()}[/dim]")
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


def _snapshot_and_audit(paths: Paths, component: Component, *, strict: bool = False) -> str:
    """Snapshot, scan and persist the audit result. Exits on rejection/block."""
    if not component.source_path:
        console.print(f"[red]{component.id}[/red] has no source path")
        raise typer.Exit(EXIT_VALIDATION)
    try:
        snap = snapshot(component.source_path, paths)
    except SnapshotError as error:
        console.print(f"[red]snapshot rejected[/red] ({error.code}): {error}")
        raise typer.Exit(EXIT_VALIDATION) from error

    console.print(f"snapshot {snap.digest} — {snap.file_count} files, {snap.total_bytes} bytes")
    result = security.scan_directory(snap.path)
    status = security.decide(result.findings, strict=strict)
    console.print(
        f"scanner {result.files_scanned} files, "
        + ", ".join(f"{name}={count}" for name, count in result.counts.items() if count)
    )
    _print_findings(result.findings)

    component.digest = snap.digest
    component.lifecycle = "snapshotted"
    component.snapshot_at = registry.utcnow()
    component.audit_status = status
    component.findings = [finding.to_dict() for finding in result.findings]
    component.scanner_version = security.SCANNER_VERSION
    component.ruleset_version = security.RULESET_VERSION
    registry.save(paths, component)

    if status == "blocked":
        console.print("[red]blocked[/red]: critical findings cannot be enabled")
        raise typer.Exit(EXIT_SECURITY)
    return status


def _enable(
    paths: Paths,
    component_id: str,
    *,
    yes: bool,
    strict: bool,
    project_root: Path | None,
    noun: str,
) -> None:
    component = registry.resolve(paths, component_id, project_root)
    if component is None:
        known = ", ".join(item.id for item in _merged(paths, project_root)[0]) or "none"
        console.print(f"[red]unknown {noun}:[/red] {component_id} (known: {known})")
        raise typer.Exit(EXIT_USAGE)

    if component.digest and component.audit_status in {"blocked", "modified_since_audit"}:
        console.print(
            f"[red]{component.id}[/red] is {component.audit_status}; "
            f"run `gaara {noun} refresh` first."
        )
        raise typer.Exit(EXIT_SECURITY)

    if not component.digest:
        _snapshot_and_audit(paths, component, strict=strict)

    if not component.activatable:
        if not yes:
            console.print("[yellow]not enabled[/yellow]: decision pending")
            raise typer.Exit(EXIT_SECURITY)
        component.audit_status = "approved_by_user"

    if not yes:
        if not sys.stdin.isatty():
            console.print("[red]confirmation required[/red]: use --yes in non-interactive mode")
            raise typer.Exit(EXIT_USAGE)
        if not typer.confirm(f"Enable {component.id} ({component.audit_status})?", default=False):
            console.print("aborted; nothing enabled")
            raise typer.Exit(0)

    component.enabled = True
    registry.save(paths, component)
    console.print(f"[green]enabled[/green] {component.id}")


def _import_component(paths: Paths, raw_path: str, kind: Kind) -> None:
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


def _list(paths: Paths, project_root: Path | None, kind: Kind, title: str) -> None:
    components, issues = _merged(paths, project_root)
    selected = [component for component in components if component.kind == kind.value]
    if not selected:
        console.print(f"[dim]no {title.lower()} found in {paths.config}[/dim]")
        _print_issues(issues)
        return

    table = Table(title=title)
    table.add_column("id", no_wrap=True)
    table.add_column("scope", no_wrap=True)
    table.add_column("state", no_wrap=True)
    table.add_column("audit", overflow="fold")
    table.add_column("enabled", no_wrap=True)
    table.add_column("digest", no_wrap=True)
    for component in selected:
        table.add_row(
            component.id,
            component.scope,
            "snapshotted" if component.digest else component.lifecycle,
            _audit_label(component.audit_status),
            "yes" if component.enabled else "no",
            _short(component.digest),
        )
    console.print(table)
    _print_issues(issues)


@skill_app.command("list")
def skill_list(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    agent: str | None = typer.Option(
        None, "--agent", help="Show the assigned/candidate skill view for one agent id."
    ),
    profile: str = typer.Option("default", "--profile", help="Profile to resolve for --agent."),
) -> None:
    """List discovered and registered skills, or one agent's skill view."""
    paths = _paths()
    project_root = _project_root(project)
    if agent is None:
        _list(paths, project_root, Kind.skill, "Skills")
        return
    _list_agent_skills(paths, agent, profile, project_root)


def _list_agent_skills(
    paths: Paths, agent_id: str, profile: str, project_root: Path | None
) -> None:
    effective = _resolve_effective(paths, profile, project_root)

    assigned = resolver.assigned_skills(effective, agent_id)
    if assigned:
        table = Table(title=f"Assigned skills — {agent_id}")
        table.add_column("id", no_wrap=True)
        table.add_column("enabled", no_wrap=True)
        for skill_id in assigned:
            table.add_row(skill_id, "yes" if effective.skills.get(skill_id, False) else "no")
        console.print(table)
    else:
        console.print(f"[dim]no assigned skills for {agent_id}[/dim]")

    suggestions = resolver.candidate_skills(paths, effective, agent_id, project_root=project_root)
    if suggestions:
        table = Table(title="Candidate skills (tag suggestions)")
        table.add_column("id", no_wrap=True)
        table.add_column("matched tags")
        for suggestion in suggestions:
            table.add_row(suggestion.id, ", ".join(suggestion.tags_matched))
        console.print(table)
        console.print("[dim]suggestions only — never applied automatically[/dim]")
    else:
        console.print("[dim]no candidate skills[/dim]")

    _print_diagnostics(effective.diagnostics)


@skill_app.command("enable")
def skill_enable(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
    strict: bool = typer.Option(False, "--strict", help="Apply strict thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
) -> None:
    """Snapshot, audit and enable one skill (single flow)."""
    _enable(
        _paths(),
        component_id,
        yes=yes,
        strict=strict,
        project_root=_project_root(project),
        noun="skill",
    )


@skill_app.command("refresh")
def skill_refresh(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    strict: bool = typer.Option(False, "--strict", help="Apply strict thresholds."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ skills."),
) -> None:
    """Re-snapshot a skill from its source and audit the new content."""
    paths = _paths()
    component = registry.resolve(paths, component_id, _project_root(project))
    if component is None:
        console.print(f"[red]unknown skill:[/red] {component_id}")
        raise typer.Exit(EXIT_USAGE)

    before = component.digest
    _snapshot_and_audit(paths, component, strict=strict)

    if before is None:
        console.print(f"[green]audited[/green] {component.id} ({component.audit_status})")
    elif component.digest != before:
        component.enabled = False
        registry.save(paths, component)
        console.print("[yellow]content changed[/yellow]: previous approval invalidated")
    else:
        console.print("[green]snapshot unchanged[/green]")


@skill_app.command("add")
def skill_add(path: str = typer.Argument(..., help="Path to a skill directory.")) -> None:
    """Import (snapshot + audit) a skill from an explicit path. Does not enable it."""
    _import_component(_paths(), path, Kind.skill)


@agent_app.command("list")
def agent_list(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """List discovered and registered agents."""
    _list(_paths(), _project_root(project), Kind.agent, "Agents")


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
) -> None:
    """Audit and enable one agent."""
    _enable(
        _paths(),
        component_id,
        yes=yes,
        strict=strict,
        project_root=_project_root(project),
        noun="agent",
    )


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
    state = trust.status(_paths(), path)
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
def profile_list() -> None:
    """List global profiles (from <config>/profiles/)."""
    paths = _paths()
    names = _profile_names(paths)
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
) -> None:
    """Resolve a profile and print the effective configuration."""
    paths = _paths()
    effective = _resolve_effective(paths, name, _project_root(project))

    console.print(f"profile: {effective.name}")
    console.print(f"host: {effective.host}")
    console.print(f"layers: {', '.join(effective.layers) if effective.layers else 'none'}")

    _print_bool_map("Agents", effective.agents)
    _print_bool_map("Skills", effective.skills)

    if effective.assignments:
        table = Table(title="Assignments")
        table.add_column("agent", no_wrap=True)
        table.add_column("skills")
        for agent_id in sorted(effective.assignments):
            table.add_row(agent_id, ", ".join(effective.assignments[agent_id]) or "-")
        console.print(table)
    else:
        console.print("[dim]no assignments[/dim]")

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
    profile: str = typer.Option("default", "--profile", help="Profile to validate."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Resolve a profile and check references and dependencies."""
    paths = _paths()
    project_root = _project_root(project)
    try:
        effective = resolver.resolve(paths, profile=profile, project_root=project_root)
    except (resolver.ResolveError, profiles.ProfileError) as error:
        _fail_profile(paths, profile, error)

    known = resolver.known_components(paths, project_root=project_root)
    diagnostics = list(effective.diagnostics)
    diagnostics.extend(resolver.check_dependencies(effective, known))
    _print_diagnostics(diagnostics)

    fatal = {"reference_missing", "dependency_missing", "delegates_to_missing"}
    if any(diagnostic.code in fatal for diagnostic in diagnostics):
        raise typer.Exit(EXIT_VALIDATION)
    console.print("[green]ok[/green]")


@app.command("install")
def install(
    host: str = typer.Option("opencode", help="Target host (only 'opencode' in the MVP)."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show the plan without writing."),
) -> None:
    """Materialize enabled skills into the host from approved snapshots."""
    if host != "opencode":
        console.print(f"[red]unsupported host:[/red] {host}")
        raise typer.Exit(EXIT_USAGE)

    paths = _paths()
    components = registry.list_components(paths)
    enabled = [component for component in components if component.enabled]
    skills = [component for component in enabled if component.kind == Kind.skill.value]
    agents = [component for component in enabled if component.kind == Kind.agent.value]

    if agents:
        console.print(
            f"[yellow]{len(agents)} agent(s) enabled but agent materialization "
            "lands in Phase 5[/yellow]"
        )
    if not skills:
        console.print("[dim]nothing to install; run `gaara skill enable <id>` first[/dim]")
        return

    for component in skills:
        try:
            plan = opencode.install_skill(paths, component, dry_run=dry_run)
        except opencode.AdapterError as error:
            console.print(f"[red]{component.id}[/red] ({error.code}): {error}")
            raise typer.Exit(EXIT_CONFLICT) from error
        verb = "would " if dry_run else ""
        console.print(f"{verb}{plan.action}: {plan.target} ({len(plan.files)} files)")


@app.command("doctor")
def doctor() -> None:
    """Validate store integrity, managed files and the host directory."""
    paths = _paths()
    problems = 0

    table = Table(title="Snapshots")
    table.add_column("component")
    table.add_column("digest")
    table.add_column("state")
    for component in registry.list_components(paths):
        if not component.digest:
            continue
        try:
            revalidate(paths, component.digest)
            state = "ok"
        except SnapshotError as error:
            state = error.code
            problems += 1
        table.add_row(component.id, _short(component.digest), state)
    console.print(table)

    drift = opencode.inspect(paths)
    if drift:
        table = Table(title="Host inventory")
        for column in ("component", "state", "path"):
            table.add_column(column)
        for row in drift:
            table.add_row(row["component"], row["state"], row["path"])
            if row["state"] != "ok":
                problems += 1
        console.print(table)
    else:
        console.print("[dim]no managed host files[/dim]")

    console.print(f"opencode config: {opencode_config_dir()}")
    if not opencode_config_dir().is_dir():
        console.print("[yellow]host config directory not found[/yellow]")
        problems += 1

    console.print(f"problems: {problems}")
    raise typer.Exit(0)


def main() -> None:
    """Console-script entrypoint."""
    app()


if __name__ == "__main__":
    main()
