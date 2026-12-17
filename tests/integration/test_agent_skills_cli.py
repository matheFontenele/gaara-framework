"""Agent-centric skill management: ``gaara agent skills list/add/remove`` (+ ``--apply``).

Drives the new commands against the shared ``paths`` fixtures: short-name resolution,
assign/unassign, the gap view, and the one-command ``--apply`` (enable + install).
"""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara.adapters import opencode
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

SKILL_SLUG = "coletor-codigo"
SKILL_ID = f"local/{SKILL_SLUG}"
AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"


def _skill(paths: Paths, *, slug: str = SKILL_SLUG) -> Path:
    directory = write_skill(paths.skills_dir / slug, body="# Skill\n")
    (directory / "skill.yaml").write_text(
        "schema_version: 1\nname: Coletor\ndescription: skill de teste\ntags: [coding]\n",
        encoding="utf-8",
    )
    return directory


def _agent(paths: Paths) -> Path:
    return write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
            "tags: [research]\n"
            "accepted_skill_tags: [coding]\n"
        ),
    )


def test_skill_add_agent_flag_assigns(paths: Paths, tmp_path: Path) -> None:
    _agent(paths)
    directory = tmp_path / SKILL_SLUG
    directory.mkdir()
    (directory / "SKILL.md").write_text("# Skill\n", encoding="utf-8")

    added = runner.invoke(app, ["skill", "add", str(directory), "--agent", AGENT_SLUG])
    assert added.exit_code == 0, added.stdout
    assert SKILL_ID in added.stdout

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert "Skills atribuídas" in listed.stdout
    assert SKILL_ID in listed.stdout


def test_skill_add_without_agent_non_tty_just_imports(paths: Paths, tmp_path: Path) -> None:
    _agent(paths)
    directory = tmp_path / SKILL_SLUG
    directory.mkdir()
    (directory / "SKILL.md").write_text("# Skill\n", encoding="utf-8")

    added = runner.invoke(app, ["skill", "add", str(directory)])  # no --agent, no TTY
    assert added.exit_code == 0, added.stdout

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert "nenhuma skill atribuída" in listed.stdout


def test_skill_add_apply_installs(paths: Paths, tmp_path: Path) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    directory = tmp_path / SKILL_SLUG
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {SKILL_SLUG}\ndescription: skill de teste\n---\n\n# Skill\n",
        encoding="utf-8",
    )

    added = runner.invoke(
        app, ["skill", "add", str(directory), "--agent", AGENT_SLUG, "--apply", "--yes"]
    )
    assert added.exit_code == 0, added.stdout

    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    assert (host / "skills" / skill_host / "SKILL.md").is_file()


def test_agent_skills_add_short_names_then_list_shows_gap(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)

    added = runner.invoke(app, ["agent", "skills", "add", AGENT_SLUG, SKILL_SLUG])
    assert added.exit_code == 0, added.stdout
    assert SKILL_ID in added.stdout  # resolves the short name and reports the full id

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert listed.exit_code == 0, listed.stdout
    assert "Skills atribuídas" in listed.stdout
    assert SKILL_ID in listed.stdout
    assert "lacuna:" in listed.stdout  # assigned but not enabled yet


def test_agent_skills_list_shows_candidates(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert listed.exit_code == 0, listed.stdout
    assert "Skills candidatas" in listed.stdout  # skill tags match the agent's accepted tags


def test_agent_skills_add_multiple_skills(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)
    _skill(paths, slug="outro-coletor")

    added = runner.invoke(app, ["agent", "skills", "add", AGENT_SLUG, SKILL_SLUG, "outro-coletor"])
    assert added.exit_code == 0, added.stdout

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert SKILL_ID in listed.stdout
    assert "local/outro-coletor" in listed.stdout


def test_agent_skills_remove_short_names(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)
    assert runner.invoke(app, ["agent", "skills", "add", AGENT_SLUG, SKILL_SLUG]).exit_code == 0

    removed = runner.invoke(app, ["agent", "skills", "remove", AGENT_SLUG, SKILL_SLUG])
    assert removed.exit_code == 0, removed.stdout

    listed = runner.invoke(app, ["agent", "skills", "list", AGENT_SLUG])
    assert "nenhuma skill atribuída" in listed.stdout


def test_short_name_lifecycle_enable_disable_remove(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)

    assert runner.invoke(app, ["agent", "enable", AGENT_SLUG, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "enable", SKILL_SLUG, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "disable", SKILL_SLUG]).exit_code == 0
    assert runner.invoke(app, ["agent", "disable", AGENT_SLUG]).exit_code == 0
    assert runner.invoke(app, ["skill", "remove", SKILL_SLUG]).exit_code == 0
    assert runner.invoke(app, ["agent", "remove", AGENT_SLUG]).exit_code == 0


def test_agent_skills_add_unknown_skill_exits_usage(paths: Paths) -> None:
    _agent(paths)
    bad = runner.invoke(app, ["agent", "skills", "add", AGENT_SLUG, "nao-existe"])
    assert bad.exit_code == 1
    assert "unknown skill" in bad.stdout


def test_agent_skills_add_apply_enables_and_installs(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0

    applied = runner.invoke(
        app, ["agent", "skills", "add", AGENT_SLUG, SKILL_SLUG, "--apply", "--yes"]
    )
    assert applied.exit_code == 0, applied.stdout

    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    assert (host / "skills" / skill_host / "SKILL.md").is_file()

    agent_host = opencode.host_id_for(AGENT_ID, "agent")
    agent_text = (host / "agents" / f"{agent_host}.md").read_text(encoding="utf-8")
    assert f'resource: "{skill_host}"' in agent_text  # assigned skill allowed on the agent
