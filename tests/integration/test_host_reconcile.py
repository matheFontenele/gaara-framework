"""Host reconcile via the CLI: a plain ``install`` cleans up disabled artifacts.

``disable`` (without ``--apply``) only flips the profile; the materialized host file
stays behind. ``plan`` now reconciles, so the next ``install`` removes the stale managed
file — unless it was modified, which is a fatal conflict. Mirrors the temp-pack setup in
``test_phase5``/``test_starter_pack``.
"""

from __future__ import annotations

import os
from pathlib import Path

from typer.testing import CliRunner

from gaara.adapters import opencode
from gaara.cli import EXIT_CONFLICT, app
from gaara.paths import Paths

runner = CliRunner()
PACKAGES = Path(__file__).resolve().parents[2] / "packages"

AGENT_ID = "builtin/orchestrator"
AGENT_HOST = opencode.host_id_for(AGENT_ID, "agent")  # gaara-orchestrator


def _host_agent() -> Path:
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"]) / "agents" / f"{AGENT_HOST}.md"


def _inventory_ids(paths: Paths) -> set[str]:
    return {entry.component_id for entry in opencode.load_inventory(paths).entries}


def _enable_install(monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    installed = runner.invoke(app, ["install"])
    assert installed.exit_code == 0, installed.stdout
    assert _host_agent().is_file()


def test_install_removes_disabled_agent(paths: Paths, monkeypatch) -> None:
    _enable_install(monkeypatch)

    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    assert _host_agent().is_file()  # disable without --apply leaves the file behind

    applied = runner.invoke(app, ["install"])
    assert applied.exit_code == 0, applied.stdout
    assert not _host_agent().exists()
    assert AGENT_ID not in _inventory_ids(paths)


def test_install_conflict_preserves_modified_agent(paths: Paths, monkeypatch) -> None:
    _enable_install(monkeypatch)

    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    edited = _host_agent().read_text(encoding="utf-8") + "hand edit\n"
    _host_agent().write_text(edited, encoding="utf-8")

    result = runner.invoke(app, ["install"])
    assert result.exit_code == EXIT_CONFLICT, result.stdout
    assert _host_agent().read_text(encoding="utf-8") == edited  # preserved
    assert AGENT_ID in _inventory_ids(paths)


def test_install_dry_run_prints_would_remove(paths: Paths, monkeypatch) -> None:
    _enable_install(monkeypatch)

    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    dry = runner.invoke(app, ["install", "--dry-run"])
    assert dry.exit_code == 0, dry.stdout
    assert "would remove" in dry.stdout
    assert _host_agent().is_file()  # dry-run writes nothing
    assert AGENT_ID in _inventory_ids(paths)


def test_install_reconcile_is_idempotent(paths: Paths, monkeypatch) -> None:
    _enable_install(monkeypatch)
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0

    assert runner.invoke(app, ["install"]).exit_code == 0
    again = runner.invoke(app, ["install"])
    assert again.exit_code == 0, again.stdout
    assert _inventory_ids(paths) == set()
