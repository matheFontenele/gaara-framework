"""``gaara agent model set/reset``: per-agent model override in the active profile."""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara import profiles
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"
MODEL = "provider-a/model-a"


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


def test_model_set_writes_override(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == MODEL


def test_model_set_keeps_special_chars(paths: Paths) -> None:
    _agent(paths)
    model = "openai/gpt-4o:mini@2024"
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, model])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == model


def test_model_reset_removes_override(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL]).exit_code == 0
    result = runner.invoke(app, ["agent", "model", "reset", AGENT_SLUG])
    assert result.exit_code == 0, result.stdout
    assert AGENT_ID not in profiles.load_global(paths, "default").models


def test_model_reset_absent_is_idempotent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "reset", AGENT_SLUG])
    assert result.exit_code == 0, result.stdout


def test_model_set_unknown_agent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", "nao-existe", MODEL])
    assert result.exit_code == 1


def test_model_set_invalid_format(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, "sem-barra"])
    assert result.exit_code != 0
    assert "provider/model" in result.stdout


def test_model_set_apply_materializes(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL, "--apply"])
    assert result.exit_code == 0, result.stdout
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    md = host / "agents" / "gaara-local-pesquisador.md"
    assert f"model: {MODEL}" in md.read_text(encoding="utf-8")


def test_model_set_apply_disabled_agent_does_not_crash(paths: Paths) -> None:
    _agent(paths)  # agent is NOT enabled in the profile
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL, "--apply"])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == MODEL
