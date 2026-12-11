"""``gaara agent skills list --json`` — machine-readable payload for the panel.

The OpenCode panel sources its add/remove skill dialog from this command, so the
shape is locked here. Hermetic: only local components plus a test profile.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"

AGENT_SLUG = "alpha"
AGENT_ID = f"local/{AGENT_SLUG}"

_AGENT_YAML = (
    "schema_version: 1\n"
    "name: Alpha\n"
    "description: agente de teste\n"
    "prompt: PROMPT.md\n"
    "tags: [implementation]\n"
)

_ASSIGNED_PROFILE = (
    "schema_version: 1\n"
    "profile:\n  name: default\n  host: opencode\n"
    "assignments:\n"
    f"  {AGENT_ID}:\n    skills: [local/tool]\n"
)


def _write_profile(paths: Paths, body: str) -> None:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "default.yaml").write_text(body, encoding="utf-8")


def test_agent_skills_json_shape_and_partition(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_AGENT_YAML)
    write_skill(paths.skills_dir / "tool", body="# tool\n")
    write_skill(paths.skills_dir / "brainstorming", body="# brainstorm\n")
    _write_profile(paths, _ASSIGNED_PROFILE)

    result = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG, "--json"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)

    assert set(payload) == {"agent", "assigned", "candidates", "available"}
    assert payload["agent"] == AGENT_ID

    assigned_ids = [entry["id"] for entry in payload["assigned"]]
    assert "local/tool" in assigned_ids
    assert {"id", "enabled", "installed"} <= set(payload["assigned"][0])

    assert "local/tool" not in payload["available"]
    assert "local/brainstorming" in payload["available"]


def test_agent_skills_json_stays_parseable_narrow_width(paths: Paths, monkeypatch) -> None:
    """A narrow console must not hard-wrap the JSON into invalid control characters."""
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    monkeypatch.setenv("COLUMNS", "20")
    write_agent(paths.agents_dir / AGENT_SLUG, agent_yaml=_AGENT_YAML)
    write_skill(paths.skills_dir / "tool", body="# tool\n")
    _write_profile(paths, _ASSIGNED_PROFILE)

    result = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG, "--json"])
    assert result.exit_code == 0, result.stdout
    # Hard-wrapped console output would insert raw newlines inside string literals.
    assert json.loads(result.stdout)["agent"] == AGENT_ID


def test_agent_skills_json_no_assignment_yields_empty_assigned(paths: Paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    write_agent(paths.agents_dir / "beta", agent_yaml=_AGENT_YAML)
    _write_profile(paths, "schema_version: 1\nprofile:\n  name: default\n  host: opencode\n")

    result = runner.invoke(app, ["agent", "skills", "list", "beta", "--json"])
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["assigned"] == []
