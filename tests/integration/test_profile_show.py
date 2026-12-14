"""``gaara profile show`` — compact default vs. ``--full`` detail.

The default view must fit the OpenCode panel dialog: one header line, one counts
line and a single per-agent table. The four detailed tables stay behind ``--full``.
"""

from __future__ import annotations

from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
PROFILE = "team"
AGENT_ID = "local/alpha"
SKILL_ID = "local/tool"


def _seed(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / "alpha",
        agent_yaml=(
            "schema_version: 1\nname: Alpha\ndescription: agente de teste\nprompt: PROMPT.md\n"
        ),
    )
    write_skill(paths.skills_dir / "tool")
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{PROFILE}.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        f"  name: {PROFILE}\n"
        "  host: opencode\n"
        "agents:\n"
        f"  {AGENT_ID}: {{enabled: true}}\n"
        "skills:\n"
        f"  {SKILL_ID}: {{enabled: true}}\n"
        "assignments:\n"
        f"  {AGENT_ID}:\n"
        f"    skills: [{SKILL_ID}]\n"
        "models:\n"
        f"  {AGENT_ID}: acme/one\n",
        encoding="utf-8",
    )


def test_default_is_compact(paths: Paths) -> None:
    _seed(paths)
    result = runner.invoke(app, ["profile", "show", PROFILE])
    assert result.exit_code == 0, result.stdout
    out = result.stdout

    assert "agentes 1/1" in out and "modelos 1" in out
    assert "Agentes" in out and "skills" in out
    assert "Atribuições" not in out and "Modelos" not in out

    row = next(line for line in out.splitlines() if "alpha" in line)
    assert "yes" in row and "acme/one" in row  # enabled + model + skills count
    assert "local/" not in out  # prefix stripped for display


def test_full_keeps_detail(paths: Paths) -> None:
    _seed(paths)
    result = runner.invoke(app, ["profile", "show", PROFILE, "--full"])
    assert result.exit_code == 0, result.stdout
    assert "Atribuições" in result.stdout and "Modelos" in result.stdout


def test_default_empty_agents(paths: Paths) -> None:
    result = runner.invoke(app, ["profile", "show", "default"])
    assert result.exit_code == 0, result.stdout
    assert "sem agentes" in result.stdout
