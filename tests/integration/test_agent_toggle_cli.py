"""``gaara list --json`` and ``agent enable/disable --apply`` (host materialization)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"


def _agent(paths: Paths) -> Path:
    return write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
        ),
    )


def _host_agent() -> Path:
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    return host / "agents" / "gaara-local-pesquisador.md"


def test_list_json_includes_disabled_agent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["list", "--json"])
    assert result.exit_code == 0, result.stdout
    data = json.loads(result.stdout)
    row = next(item for item in data if item["id"] == AGENT_ID)
    assert row["kind"] == "agent"
    assert row["enabled"] is False


def test_list_json_includes_agent_category(paths: Paths, monkeypatch) -> None:
    packages = Path(__file__).resolve().parents[2] / "packages"
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(packages))
    _agent(paths)
    result = runner.invoke(app, ["list", "--json"])
    assert result.exit_code == 0, result.stdout
    data = {item["id"]: item for item in json.loads(result.stdout)}

    assert data["builtin/orchestrator"]["category"] == "coordination"
    assert data[AGENT_ID]["category"] == "community"
    assert data["builtin/g-orchestrator"]["category"] is None


def test_enable_apply_creates_host_file(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"])
    assert result.exit_code == 0, result.stdout
    assert _host_agent().is_file()


def test_disable_apply_removes_host_file(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"]).exit_code == 0
    assert _host_agent().is_file()
    result = runner.invoke(app, ["agent", "disable", AGENT_ID, "--apply"])
    assert result.exit_code == 0, result.stdout
    assert not _host_agent().exists()


def test_toggle_is_idempotent(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0


def _delegating_agent(paths: Paths, slug: str, delegates: list[str]) -> None:
    write_agent(
        paths.agents_dir / slug,
        agent_yaml=(
            "schema_version: 1\n"
            f"name: {slug}\n"
            "description: Agente de teste\n"
            "prompt: PROMPT.md\n"
            "routing:\n"
            f"  delegates_to: [{', '.join(delegates)}]\n"
        ),
    )


def _enable(paths: Paths, component_id: str) -> None:
    result = runner.invoke(app, ["agent", "enable", component_id, "--yes"])
    assert result.exit_code == 0, result.stdout


def test_disable_warns_about_enabled_delegators(paths: Paths) -> None:
    _delegating_agent(paths, "orquestrador", [AGENT_ID])
    _agent(paths)
    _enable(paths, "local/orquestrador")
    _enable(paths, AGENT_ID)

    result = runner.invoke(app, ["agent", "disable", AGENT_ID])
    assert result.exit_code == 0, result.stdout
    assert f"warning: agents delegate {AGENT_ID}: local/orquestrador" in result.stdout


def test_disable_skips_warning_when_delegator_disabled(paths: Paths) -> None:
    _delegating_agent(paths, "orquestrador", [AGENT_ID])
    _agent(paths)
    _enable(paths, "local/orquestrador")
    _enable(paths, AGENT_ID)
    assert runner.invoke(app, ["agent", "disable", "local/orquestrador"]).exit_code == 0

    result = runner.invoke(app, ["agent", "disable", AGENT_ID])
    assert result.exit_code == 0, result.stdout
    assert "agents delegate" not in result.stdout
