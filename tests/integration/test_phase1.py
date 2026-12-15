"""Phase 1 end-to-end: agent import, project trust, collisions (CLI surface)."""

from __future__ import annotations

from pathlib import Path

from conftest import make_symlink
from typer.testing import CliRunner

from gaara import registry, resolver
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

AGENT_YAML = """\
schema_version: 1
name: Agente de Teste
description: Agente criado no teste
prompt: PROMPT.md
tags: [coding]
"""


def _agent_dir(base: Path, name: str = "meu-agente") -> Path:
    directory = base / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "agent.yaml").write_text(AGENT_YAML, encoding="utf-8")
    (directory / "PROMPT.md").write_text("# Prompt\n", encoding="utf-8")
    return directory


def test_agent_add_list_enable(paths: Paths, tmp_path: Path) -> None:
    directory = _agent_dir(tmp_path / "fonte")

    added = runner.invoke(app, ["agent", "add", str(directory)])
    assert added.exit_code == 0, added.stdout
    record = registry.load(paths, "local/meu-agente")
    assert record is not None
    assert record.kind == "agent"
    assert resolver.resolve(paths).agents.get("local/meu-agente", False) is False

    listed = runner.invoke(app, ["agent", "list"])
    assert listed.exit_code == 0
    assert "local/meu-agente" in listed.stdout

    enabled = runner.invoke(app, ["agent", "enable", "local/meu-agente", "--yes"])
    assert enabled.exit_code == 0, enabled.stdout
    assert resolver.resolve(paths).agents.get("local/meu-agente") is True


def test_agent_add_rejects_invalid_manifest(paths: Paths, tmp_path: Path) -> None:
    directory = tmp_path / "quebrado"
    directory.mkdir()
    (directory / "agent.yaml").write_text("name: X\n", encoding="utf-8")  # no description/prompt

    result = runner.invoke(app, ["agent", "add", str(directory)])
    assert result.exit_code == 2
    assert registry.load(paths, "local/quebrado") is None


def test_agent_add_rejects_symlinked_directory(paths: Paths, tmp_path: Path) -> None:
    real = _agent_dir(tmp_path / "real")
    link = tmp_path / "link"
    make_symlink(link, real, target_is_directory=True)

    result = runner.invoke(app, ["agent", "add", str(link)])
    assert result.exit_code == 2
    assert registry.load(paths, "local/link") is None


def test_skill_add_outside_dropin(paths: Paths, tmp_path: Path) -> None:
    directory = tmp_path / "skill-externa"
    directory.mkdir()
    (directory / "SKILL.md").write_text("# Externa\n", encoding="utf-8")

    result = runner.invoke(app, ["skill", "add", str(directory)])
    assert result.exit_code == 0, result.stdout
    record = registry.load(paths, "local/skill-externa")
    assert record is not None
    assert record.kind == "skill"
    assert record.source_path == str(directory.resolve())


def test_agent_add_conflicting_source(paths: Paths, tmp_path: Path) -> None:
    first = _agent_dir(tmp_path / "a")
    second = _agent_dir(tmp_path / "b")

    assert runner.invoke(app, ["agent", "add", str(first)]).exit_code == 0
    conflict = runner.invoke(app, ["agent", "add", str(second)])
    assert conflict.exit_code == 5
    assert "conflict" in conflict.stdout.lower()


def test_project_trust_cli_flow(paths: Paths, tmp_path: Path) -> None:
    project = tmp_path / "projeto"
    skill = project / ".gaara" / "skills" / "proj-skill"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("# Project Skill\n", encoding="utf-8")

    status = runner.invoke(app, ["project", "status", str(project)])
    assert status.exit_code == 0
    assert "not trusted" in status.stdout

    untrusted_list = runner.invoke(app, ["skill", "list", "--project", str(project)])
    assert "project_untrusted" in untrusted_list.stdout
    assert "local/proj-skill" not in untrusted_list.stdout

    trusted = runner.invoke(app, ["project", "trust", str(project), "--yes"])
    assert trusted.exit_code == 0, trusted.stdout
    assert "trusted" in trusted.stdout

    trusted_list = runner.invoke(app, ["skill", "list", "--project", str(project)])
    assert "local/proj-skill" in trusted_list.stdout

    # Trust reveals the candidate but does not enable it.
    record = registry.load(paths, "local/proj-skill")
    assert record is None

    revoked = runner.invoke(app, ["project", "untrust", str(project)])
    assert revoked.exit_code == 0
    assert "untrusted" in revoked.stdout

    after = runner.invoke(app, ["skill", "list", "--project", str(project)])
    assert "local/proj-skill" not in after.stdout
