"""Doctor flags profile-vs-host materialization drift (v0.2.0 regression).

``doctor`` used to compare only the host file sha against the inventory (what GAARA
wrote at install time), so a profile-only change (a skill assignment or a model
override) that never reached the host was invisible and the doctor fell back to the
wrong divergence ("profile differs from shipped" → suggests ``profile refresh``).
These cases drive the CLI against a local agent+skill (no shipped pack, so
``profile_divergent`` cannot confound) and assert the plan-based check points to
``gaara install``.
"""

from __future__ import annotations

import os
import re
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
MODEL = "acme/one"


def _skill(paths: Paths) -> Path:
    directory = write_skill(paths.skills_dir / SKILL_SLUG, body="# Skill\n")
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


def _setup_installed(paths: Paths) -> None:
    """Local agent+skill, enabled and assigned in the profile, materialized in the host."""
    _skill(paths)
    _agent(paths)
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID]).exit_code == 0
    assert runner.invoke(app, ["install"]).exit_code == 0


def _doctor() -> str:
    result = runner.invoke(app, ["doctor", "--host", "opencode"])
    assert result.exit_code == 0, result.stdout
    return result.stdout


def _score(out: str) -> int:
    match = re.search(r"saúde: (\d+)/100", out)
    assert match is not None, out
    return int(match.group(1))


def _agent_host_file() -> Path:
    host_id = opencode.host_id_for(AGENT_ID, "agent")
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"]) / "agents" / f"{host_id}.md"


def test_remove_skill_without_install_flags_materialization(paths: Paths) -> None:
    _setup_installed(paths)

    remove = runner.invoke(app, ["agent", "skills", "remove", AGENT_ID, SKILL_ID])
    assert remove.exit_code == 0, remove.stdout

    out = _doctor()
    assert "not materialized in the host" in out, out
    assert "`gaara install`" in out, out
    assert _score(out) < 100, out

    assert runner.invoke(app, ["install"]).exit_code == 0
    assert "saúde: 100/100" in _doctor()


def test_readd_skill_without_install_flags_materialization(paths: Paths) -> None:
    _setup_installed(paths)

    # Remove WITH --apply: the host loses the grant and the doctor stays green.
    assert (
        runner.invoke(app, ["agent", "skills", "remove", AGENT_ID, SKILL_ID, "--apply"]).exit_code
        == 0
    )
    assert "saúde: 100/100" in _doctor()

    # Re-enable the skill (does not install) and re-add the grant WITHOUT --apply:
    # the profile renders the grant again but the host lags.
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "skills", "add", AGENT_ID, SKILL_ID]).exit_code == 0
    out = _doctor()
    assert "expected content from the profile is not materialized in the host" in out, out
    assert _score(out) < 100, out

    assert runner.invoke(app, ["install"]).exit_code == 0
    assert "saúde: 100/100" in _doctor()


def test_model_set_without_apply_flags_materialization(paths: Paths) -> None:
    _setup_installed(paths)

    assert runner.invoke(app, ["agent", "model", "set", AGENT_ID, MODEL]).exit_code == 0
    out = _doctor()
    assert "not materialized in the host" in out, out
    assert _score(out) < 100, out

    assert runner.invoke(app, ["agent", "model", "set", AGENT_ID, MODEL, "--apply"]).exit_code == 0
    assert "saúde: 100/100" in _doctor()


def test_skill_remove_apply_reflects_in_host(paths: Paths) -> None:
    _setup_installed(paths)
    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    assert f'resource: "{skill_host}"' in _agent_host_file().read_text(encoding="utf-8")

    assert (
        runner.invoke(app, ["agent", "skills", "remove", AGENT_ID, SKILL_ID, "--apply"]).exit_code
        == 0
    )

    assert "saúde: 100/100" in _doctor()
    assert f'resource: "{skill_host}"' not in _agent_host_file().read_text(encoding="utf-8")


def test_skill_add_apply_reflects_in_host(paths: Paths) -> None:
    _setup_installed(paths)
    skill_host = opencode.host_id_for(SKILL_ID, "skill")

    # Drop the grant from the host, then re-add with --apply.
    assert (
        runner.invoke(app, ["agent", "skills", "remove", AGENT_ID, SKILL_ID, "--apply"]).exit_code
        == 0
    )
    assert f'resource: "{skill_host}"' not in _agent_host_file().read_text(encoding="utf-8")

    assert (
        runner.invoke(
            app, ["agent", "skills", "add", AGENT_ID, SKILL_ID, "--apply", "--yes"]
        ).exit_code
        == 0
    )

    assert "saúde: 100/100" in _doctor()
    assert f'resource: "{skill_host}"' in _agent_host_file().read_text(encoding="utf-8")
