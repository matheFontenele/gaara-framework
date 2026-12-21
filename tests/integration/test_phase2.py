"""Phase 2 end-to-end: profiles, associations and resolver (CLI surface).

Exercises the frozen ``gaara.profiles`` / ``gaara.resolver`` public API through the CLI:
``skill list --agent`` (assigned vs. tag suggestions), the ``profile`` sub-app and the
project trust gate over ``.gaara/profile.yaml``.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"
SKILL_SLUG = "coletor-codigo"
SKILL_ID = f"local/{SKILL_SLUG}"

DEFAULT_PROFILE = """\
schema_version: 1
profile:
  name: default
  host: opencode
"""

ASSIGNED_PROFILE = f"""\
schema_version: 1
profile:
  name: default
  host: opencode
agents:
  {AGENT_ID}: {{enabled: true}}
skills:
  {SKILL_ID}: {{enabled: true}}
assignments:
  {AGENT_ID}:
    skills: [{SKILL_ID}]
"""


def _write_profile(paths: Paths, name: str, body: str) -> Path:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def _global_agent(paths: Paths, *, required: list[str] | None = None) -> Path:
    required_line = f"required_skills: [{', '.join(required)}]\n" if required else ""
    return write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
            "tags: [research]\n"
            "accepted_skill_tags: [coding]\n" + required_line
        ),
    )


def _global_skill(paths: Paths, slug: str = SKILL_SLUG) -> Path:
    directory = write_skill(paths.skills_dir / slug)
    (directory / "skill.yaml").write_text(
        "schema_version: 1\nname: Coletor de Codigo\ndescription: skill de teste\ntags: [coding]\n",
        encoding="utf-8",
    )
    return directory


def test_profile_list_shows_global_profile(paths: Paths) -> None:
    _write_profile(paths, "team", "schema_version: 1\nprofile:\n  name: team\n  host: opencode\n")

    result = runner.invoke(app, ["profile", "list"])

    assert result.exit_code == 0, result.stdout
    assert "team" in result.stdout


def test_profile_list_json_reports_names_and_active(paths: Paths) -> None:
    _write_profile(paths, "team", "schema_version: 1\nprofile:\n  name: team\n  host: opencode\n")
    _write_profile(paths, "alpha", "schema_version: 1\nprofile:\n  name: alpha\n  host: opencode\n")

    use = runner.invoke(app, ["profile", "use", "team"])
    assert use.exit_code == 0, use.stdout

    result = runner.invoke(app, ["profile", "list", "--json"])

    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout) == [
        {"name": "alpha", "active": False},
        {"name": "team", "active": True},
    ]


def test_profile_list_reports_empty_dir(paths: Paths) -> None:
    result = runner.invoke(app, ["profile", "list"])

    assert result.exit_code == 0, result.stdout
    assert "no global profiles" in result.stdout


def test_skill_list_agent_candidate_then_assigned(paths: Paths) -> None:
    _global_agent(paths)
    _global_skill(paths)
    _write_profile(paths, "default", DEFAULT_PROFILE)

    candidates = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID])
    assert candidates.exit_code == 0, candidates.stdout
    assert "Skills candidatas" in candidates.stdout
    assert SKILL_ID in candidates.stdout
    assert "coding" in candidates.stdout
    assert "nenhuma skill atribuída" in candidates.stdout

    _write_profile(paths, "default", ASSIGNED_PROFILE)

    assigned = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID])
    assert assigned.exit_code == 0, assigned.stdout
    assert "Skills atribuídas" in assigned.stdout
    assert SKILL_ID in assigned.stdout
    # Once assigned, the skill is no longer offered as a tag suggestion.
    assert "nenhuma skill candidata" in assigned.stdout


def test_project_profile_requires_trust(paths: Paths, tmp_path: Path) -> None:
    _global_agent(paths)
    _write_profile(paths, "default", DEFAULT_PROFILE)

    project = tmp_path / "projeto"
    gaara = project / ".gaara"
    skill = write_skill(gaara / "skills" / "proj-skill")
    (skill / "skill.yaml").write_text(
        "schema_version: 1\nname: Project Skill\ndescription: proj\ntags: [coding]\n",
        encoding="utf-8",
    )
    (gaara / "profile.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "  host: opencode\n"
        "agents:\n"
        f"  {AGENT_ID}: {{enabled: true}}\n"
        "skills:\n"
        "  local/proj-skill: {enabled: true}\n"
        "assignments:\n"
        f"  {AGENT_ID}:\n"
        "    skills: [local/proj-skill]\n",
        encoding="utf-8",
    )

    before = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID, "--project", str(project)])
    assert before.exit_code == 0, before.stdout
    assert "project_profile_untrusted" in before.stdout
    assert "local/proj-skill" not in before.stdout

    trusted = runner.invoke(app, ["project", "trust", str(project), "--yes"])
    assert trusted.exit_code == 0, trusted.stdout

    after = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID, "--project", str(project)])
    assert after.exit_code == 0, after.stdout
    assert "project_profile_untrusted" not in after.stdout
    assert "local/proj-skill" in after.stdout


def test_project_policy_relaxation_is_rejected_monotonically(paths: Paths, tmp_path: Path) -> None:
    _write_profile(paths, "default", DEFAULT_PROFILE)

    project = tmp_path / "projeto"
    gaara = project / ".gaara"
    gaara.mkdir(parents=True)
    (gaara / "profile.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "  host: opencode\n"
        "policy:\n"
        "  scanner_enabled: false\n",
        encoding="utf-8",
    )
    assert runner.invoke(app, ["project", "trust", str(project), "--yes"]).exit_code == 0

    shown = runner.invoke(app, ["profile", "show", "default", "--project", str(project)])
    assert shown.exit_code == 0, shown.stdout
    assert "policy_relaxation_attempt" in shown.stdout
    assert "scanner_enabled=true" in shown.stdout

    validated = runner.invoke(app, ["profile", "validate", "--project", str(project)])
    assert validated.exit_code == 0, validated.stdout
    assert "policy_relaxation_attempt" in validated.stdout


def test_profile_validate_flags_missing_dependency(paths: Paths) -> None:
    _global_agent(paths, required=["local/missing"])
    _write_profile(
        paths,
        "default",
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "  host: opencode\n"
        "agents:\n"
        f"  {AGENT_ID}: {{enabled: true}}\n",
    )

    result = runner.invoke(app, ["profile", "validate"])

    assert result.exit_code == 2, result.stdout
    assert "dependency_missing" in result.stdout


def test_skill_list_agent_unknown_profile_is_usage_error(paths: Paths) -> None:
    _global_agent(paths)

    result = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID, "--profile", "ghost"])

    assert result.exit_code == 1, result.stdout
    assert "profile not found" in result.stdout.lower()
