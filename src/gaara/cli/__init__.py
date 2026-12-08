"""GAARA CLI — 0C vertical slice.

Commands: ``skill list``, ``skill enable``, ``install --host opencode`` and ``doctor``.
Exit codes follow docs/ARCHITECTURE.md §6.
"""

from __future__ import annotations

import sys

import typer
from rich.console import Console
from rich.table import Table

from gaara import registry, security
from gaara.adapters import opencode
from gaara.paths import Paths, opencode_config_dir
from gaara.registry import Component
from gaara.store import SnapshotError, revalidate, snapshot

app = typer.Typer(
    help="GAARA Framework — local-first agent & skill manager (MVP, Linux).",
    no_args_is_help=True,
)
skill_app = typer.Typer(help="Discover, snapshot, audit and enable skills.", no_args_is_help=True)
app.add_typer(skill_app, name="skill")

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


def _short(digest: str | None) -> str:
    if not digest:
        return "-"
    return digest.removeprefix("sha256:")[:12]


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


@skill_app.command("list")
def skill_list() -> None:
    """List discovered and registered skills."""
    paths = _paths()
    discovered = {component.id: component for component in registry.discover_skills(paths)}
    recorded = {component.id: component for component in registry.list_components(paths)}
    merged = {**discovered, **recorded}
    if not merged:
        console.print(f"[dim]no skills found in {paths.skills_dir}[/dim]")
        return

    table = Table(title="Skills")
    for column in ("id", "state", "audit", "enabled", "digest"):
        table.add_column(column)
    for key in sorted(merged):
        component = merged[key]
        table.add_row(
            component.id,
            "snapshotted" if component.digest else component.lifecycle,
            component.audit_status,
            "yes" if component.enabled else "no",
            _short(component.digest),
        )
    console.print(table)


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


@skill_app.command("enable")
def skill_enable(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip the confirmation prompt."),
    strict: bool = typer.Option(
        False, "--strict", help="Apply strict thresholds for this decision."
    ),
) -> None:
    """Snapshot, audit and enable one discovered skill (single flow)."""
    paths = _paths()
    component = registry.resolve(paths, component_id)
    if component is None:
        known = ", ".join(item.id for item in registry.discover_skills(paths)) or "none"
        console.print(f"[red]unknown component:[/red] {component_id} (discovered: {known})")
        raise typer.Exit(EXIT_USAGE)

    if component.digest and component.audit_status in {"blocked", "modified_since_audit"}:
        console.print(
            f"[red]{component.id}[/red] is {component.audit_status}; "
            "run `gaara skill refresh` first."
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


@skill_app.command("refresh")
def skill_refresh(
    component_id: str = typer.Argument(..., help="Component id, e.g. local/minha-skill"),
    strict: bool = typer.Option(
        False, "--strict", help="Apply strict thresholds for this decision."
    ),
) -> None:
    """Re-snapshot a skill from its source and audit the new content."""
    paths = _paths()
    component = registry.resolve(paths, component_id)
    if component is None:
        console.print(f"[red]unknown component:[/red] {component_id}")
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
    enabled = [component for component in registry.list_components(paths) if component.enabled]
    if not enabled:
        console.print("[dim]nothing enabled; run `gaara skill enable <id>` first[/dim]")
        return

    for component in enabled:
        try:
            plan = opencode.install_skill(paths, component, dry_run=dry_run)
        except opencode.AdapterError as error:
            console.print(f"[red]{component.id}[/red] ({error.code}): {error}")
            raise typer.Exit(EXIT_CONFLICT) from error
        verb = "would " if dry_run else ""
        console.print(f"{verb}{plan.action}: {plan.target} ({len(plan.files)} files)")


@app.command("doctor")
def doctor() -> None:
    """Validate store integrity, managed files and the host version."""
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
