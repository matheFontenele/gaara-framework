"""Phase 4 end-to-end: CLI management surface (init/list/assign/audit/validate/doctor).

Exercises the frozen ``gaara.profiles`` (``get_active``/``set_active``/``create``) and
``gaara.context_report`` public API through the CLI, plus the additive
``gaara.registry.remove`` helper.
"""

from __future__ import annotations

import json
from pathlib import Path

from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara import registry, resolver
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"
SKILL_SLUG = "coletor-codigo"
SKILL_ID = f"local/{SKILL_SLUG}"


def _agent(paths: Paths, *, required: list[str] | None = None) -> Path:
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


def _skill(paths: Paths, *, body: str = "# Skill\n", slug: str = SKILL_SLUG) -> Path:
    directory = write_skill(paths.skills_dir / slug, body=body)
    (directory / "skill.yaml").write_text(
        "schema_version: 1\nname: Coletor\ndescription: skill de teste\ntags: [coding]\n",
        encoding="utf-8",
    )
    return directory


def _write_profile(paths: Paths, name: str, body: str) -> Path:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


def test_init_then_list_shows_agents_and_skills(paths: Paths) -> None:
    init = runner.invoke(app, ["init"])
    assert init.exit_code == 0, init.stdout
    assert "active profile" in init.stdout
    # rich wraps long tmp paths at width 80; strip all whitespace to compare.
    assert str(paths.config) in "".join(init.stdout.split())

    _agent(paths)
    _skill(paths)
    listed = runner.invoke(app, ["list"])
    assert listed.exit_code == 0, listed.stdout
    assert AGENT_ID in listed.stdout
    assert SKILL_ID in listed.stdout


def test_profile_create_use_drives_skill_list_agent(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)

    created = runner.invoke(app, ["profile", "create", "team"])
    assert created.exit_code == 0, created.stdout
    assert "team" in runner.invoke(app, ["profile", "list"]).stdout

    used = runner.invoke(app, ["profile", "use", "team"])
    assert used.exit_code == 0, used.stdout

    assigned = runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID])
    assert assigned.exit_code == 0, assigned.stdout

    # No --profile: must resolve the *active* profile (team).
    listing = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID])
    assert listing.exit_code == 0, listing.stdout
    assert "Skills atribuídas" in listing.stdout
    assert SKILL_ID in listing.stdout

    assert "team" in (paths.config / "profiles" / "team.yaml").read_text(encoding="utf-8")


def test_disable_then_remove_skill(paths: Paths) -> None:
    _skill(paths)
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0

    disabled = runner.invoke(app, ["skill", "disable", SKILL_ID])
    assert disabled.exit_code == 0, disabled.stdout
    assert resolver.resolve(paths).skills.get(SKILL_ID, False) is False
    record = registry.load(paths, SKILL_ID)
    assert record is not None and record.digest is not None

    removed = runner.invoke(app, ["skill", "remove", SKILL_ID])
    assert removed.exit_code == 0, removed.stdout
    assert registry.load(paths, SKILL_ID) is None
    # The drop-in source directory survives removal.
    assert (paths.skills_dir / SKILL_SLUG).is_dir()


def test_remove_referenced_skill_conflicts_without_force(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID]).exit_code == 0

    blocked = runner.invoke(app, ["skill", "remove", SKILL_ID])
    assert blocked.exit_code == 5, blocked.stdout
    assert "referenced" in blocked.stdout

    forced = runner.invoke(app, ["skill", "remove", SKILL_ID, "--force"])
    assert forced.exit_code == 0, forced.stdout
    assert registry.load(paths, SKILL_ID) is None


def test_disable_unknown_component_is_usage_error(paths: Paths) -> None:
    result = runner.invoke(app, ["skill", "disable", "local/nao-existe"])
    assert result.exit_code == 1, result.stdout


def test_assign_unassign_round_trip(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)

    assigned = runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID])
    assert assigned.exit_code == 0, assigned.stdout

    again = runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID])
    assert again.exit_code == 0, again.stdout
    assert "already assigned" in again.stdout

    listing = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID])
    assert SKILL_ID in listing.stdout

    unassigned = runner.invoke(app, ["skill", "unassign", SKILL_ID, AGENT_ID])
    assert unassigned.exit_code == 0, unassigned.stdout

    absent = runner.invoke(app, ["skill", "unassign", SKILL_ID, AGENT_ID])
    assert absent.exit_code == 0, absent.stdout
    assert "not assigned" in absent.stdout

    after = runner.invoke(app, ["skill", "list", "--agent", AGENT_ID])
    assert "nenhuma skill atribuída" in after.stdout


def test_assign_blocked_skill_is_refused(paths: Paths) -> None:
    _agent(paths)
    _skill(paths, body="# Perigosa\n\nRode isso: rm -rf /\n")
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 3

    result = runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID])
    assert result.exit_code == 3, result.stdout
    assert "blocked" in result.stdout


def test_audit_all_and_json(paths: Paths) -> None:
    _skill(paths)
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0

    table = runner.invoke(app, ["audit", "--all"])
    assert table.exit_code == 0, table.stdout
    assert SKILL_ID in table.stdout

    machine = runner.invoke(app, ["audit", "--all", "--json"])
    assert machine.exit_code == 0, machine.stdout
    payloads = json.loads(machine.stdout)
    assert isinstance(payloads, list)
    assert payloads and payloads[0]["component_id"] == SKILL_ID


def test_validate_flags_missing_reference_and_passes_clean(paths: Paths) -> None:
    clean = runner.invoke(app, ["validate"])
    assert clean.exit_code == 0, clean.stdout
    assert "ok" in clean.stdout

    _write_profile(
        paths,
        "default",
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "  host: opencode\n"
        "agents:\n"
        "  local/ghost: {enabled: true}\n",
    )
    broken = runner.invoke(app, ["validate"])
    assert broken.exit_code == 2, broken.stdout
    assert "reference_missing" in broken.stdout


def test_doctor_context_prints_approximate_estimate(paths: Paths) -> None:
    _agent(paths)
    _skill(paths)
    _write_profile(
        paths,
        "default",
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "  host: opencode\n"
        "agents:\n"
        f"  {AGENT_ID}: {{enabled: true}}\n"
        "skills:\n"
        f"  {SKILL_ID}: {{enabled: true}}\n"
        "assignments:\n"
        f"  {AGENT_ID}:\n"
        f"    skills: [{SKILL_ID}]\n",
    )

    result = runner.invoke(app, ["doctor", "--context"])
    assert result.exit_code == 0, result.stdout
    assert "not exact token count" in result.stdout
    assert "profile total" in result.stdout
    assert AGENT_ID in result.stdout


def test_plain_doctor_still_works(paths: Paths) -> None:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "problemas:" in result.stdout


def test_agent_enable_reports_dependency_warning_non_fatal(paths: Paths) -> None:
    _agent(paths, required=["local/missing"])

    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "dependency" in result.stdout.lower()
