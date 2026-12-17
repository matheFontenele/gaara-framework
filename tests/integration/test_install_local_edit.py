"""`install` flags overwriting a hand-edited managed host file (#4).

Removal of a modified artifact already conflicts; only the UPDATE path was silent,
printing ``update: …`` and erasing the edit. The plan now carries
``overwrites local modification`` so ``install --dry-run`` shows it before anything runs.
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

SKILL_SLUG = "editada"
SKILL_ID = f"local/{SKILL_SLUG}"
AGENT_SLUG = "editor"
AGENT_ID = f"local/{AGENT_SLUG}"


def _setup(paths: Paths) -> None:
    write_skill(paths.skills_dir / SKILL_SLUG, body="# Skill\n")
    write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Editor\n"
            "description: agente de teste\n"
            "prompt: PROMPT.md\n"
            "tags: [implementation]\n"
        ),
    )
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["install"]).exit_code == 0


def _host() -> Path:
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])


def _dry_run() -> str:
    result = runner.invoke(app, ["install", "--dry-run"])
    assert result.exit_code == 0, result.stdout
    return result.stdout


def _flagged() -> bool:
    # Rich wraps long Windows tmp paths mid-sentence; ignore all whitespace.
    return "overwriteslocalmodification" in "".join(_dry_run().split())


def test_skill_local_edit_is_flagged(paths: Paths) -> None:
    _setup(paths)
    assert not _flagged()

    skill_file = _host() / "skills" / opencode.host_id_for(SKILL_ID, "skill") / "SKILL.md"
    skill_file.write_text("# hand-edited\n", encoding="utf-8")

    assert _flagged()


def test_agent_local_edit_is_flagged(paths: Paths) -> None:
    _setup(paths)
    assert not _flagged()

    host_id = opencode.host_id_for(AGENT_ID, "agent")
    agent_file = _host() / "agents" / f"{host_id}.md"
    agent_file.write_text("# hand-edited\n", encoding="utf-8")

    assert _flagged()
