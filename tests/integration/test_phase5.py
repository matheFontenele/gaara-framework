"""Phase 5 end-to-end: OpenCode adapter wiring (install/uninstall/doctor/lockfile).

Drives the CLI against the frozen ``gaara.adapters.opencode`` API and the shared
``paths``/``write_agent``/``write_skill`` fixtures. Asserts the host mapping, the
agent marker + assigned-skill ``allow``, idempotency, drift reporting and the
per-project ``gaara.lock``.
"""

from __future__ import annotations

import json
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


def _agent(paths: Paths, *, slug: str = AGENT_SLUG) -> Path:
    return write_agent(
        paths.agents_dir / slug,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
            "tags: [research]\n"
            "accepted_skill_tags: [coding]\n"
        ),
    )


def _enable_both(paths: Paths) -> None:
    skill = runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"])
    assert skill.exit_code == 0, skill.stdout
    agent = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"])
    assert agent.exit_code == 0, agent.stdout
    assigned = runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_ID])
    assert assigned.exit_code == 0, assigned.stdout


def _host() -> Path:
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])


def _frontmatter(agent_text: str) -> list[str]:
    """Frontmatter lines between the two leading ``---`` fences (marker lives inside)."""
    lines = agent_text.splitlines()
    assert lines[0] == "---", lines[0]
    return lines[1 : lines.index("---", 1)]


def test_install_materializes_skill_and_agent(paths: Paths) -> None:
    _skill(paths)
    _agent(paths)
    _enable_both(paths)

    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    agent_host = opencode.host_id_for(AGENT_ID, "agent")
    skill_target = _host() / "skills" / skill_host / "SKILL.md"
    agent_target = _host() / "agents" / f"{agent_host}.md"

    dry = runner.invoke(app, ["install", "--dry-run"])
    assert dry.exit_code == 0, dry.stdout
    assert "would" in dry.stdout
    assert not skill_target.exists()
    assert not agent_target.exists()

    applied = runner.invoke(app, ["install"])
    assert applied.exit_code == 0, applied.stdout
    assert skill_target.is_file()
    assert agent_target.is_file()

    agent_text = agent_target.read_text(encoding="utf-8")
    # Marker is a YAML comment inside the frontmatter (opencode v2.2.0 requirement).
    assert _frontmatter(agent_text)[0].startswith("# gaara:managed")
    assert f'resource: "{skill_host}"' in agent_text  # allow for the assigned skill

    again = runner.invoke(app, ["install"])
    assert again.exit_code == 0, again.stdout
    assert "noop" in again.stdout


def test_install_allow_uses_actual_skill_host_id_after_collision(paths: Paths) -> None:
    # Preferred host dir already holds content GAARA does not manage, so the skill
    # installs under the ``gaara-local-<slug>`` fallback (SPEC §2.3).
    preferred = _host() / "skills" / SKILL_SLUG
    preferred.mkdir(parents=True)
    (preferred / "SKILL.md").write_text("user content\n", encoding="utf-8")

    _skill(paths)
    _agent(paths)
    _enable_both(paths)

    installed = runner.invoke(app, ["install"])
    assert installed.exit_code == 0, installed.stdout

    fallback = f"gaara-local-{SKILL_SLUG}"
    assert (_host() / "skills" / fallback / "SKILL.md").is_file()

    agent_host = opencode.host_id_for(AGENT_ID, "agent")
    agent_text = (_host() / "agents" / f"{agent_host}.md").read_text(encoding="utf-8")
    assert f'resource: "{fallback}"' in agent_text  # actual installed id is allowed
    assert f'resource: "{SKILL_SLUG}"' not in agent_text  # preferred id is NOT
    # The unmanaged content is left untouched.
    assert (preferred / "SKILL.md").read_text(encoding="utf-8") == "user content\n"


def test_uninstall_removes_managed_and_preserves_modified(paths: Paths) -> None:
    _skill(paths)
    _agent(paths)
    _enable_both(paths)
    assert runner.invoke(app, ["install"]).exit_code == 0

    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    agent_host = opencode.host_id_for(AGENT_ID, "agent")
    skill_file = _host() / "skills" / skill_host / "SKILL.md"
    agent_file = _host() / "agents" / f"{agent_host}.md"
    assert skill_file.is_file() and agent_file.is_file()

    # Hand-edit one managed file: uninstall must preserve it, not delete it.
    skill_file.write_text("# mutated\n", encoding="utf-8")

    result = runner.invoke(app, ["uninstall"])
    assert result.exit_code == 0, result.stdout
    assert skill_file.is_file()  # modified -> preserved
    assert not agent_file.exists()  # untouched -> removed


def test_doctor_host_reports_drift(paths: Paths) -> None:
    _skill(paths)
    _agent(paths)
    _enable_both(paths)
    assert runner.invoke(app, ["install"]).exit_code == 0

    clean = runner.invoke(app, ["doctor", "--host", "opencode"])
    assert clean.exit_code == 0, clean.stdout
    assert "nada divergente" in clean.stdout
    assert "ok" in runner.invoke(app, ["doctor", "--all"]).stdout

    skill_host = opencode.host_id_for(SKILL_ID, "skill")
    skill_file = _host() / "skills" / skill_host / "SKILL.md"
    skill_file.write_text("# mutated\n", encoding="utf-8")

    drift = runner.invoke(app, ["doctor", "--host", "opencode"])
    assert drift.exit_code == 0, drift.stdout
    assert "modificado" in drift.stdout


def test_install_project_writes_lockfile(paths: Paths, tmp_path: Path) -> None:
    _skill(paths)
    _agent(paths)
    _enable_both(paths)
    project = tmp_path / "projeto"
    project.mkdir()

    result = runner.invoke(app, ["install", "--project", str(project)])
    assert result.exit_code == 0, result.stdout

    lock_path = project / "gaara.lock"
    assert lock_path.is_file()
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    assert lock["schema_version"] == 1
    assert lock["profile"] == "default"
    ids = {component["id"] for component in lock["components"]}
    assert {SKILL_ID, AGENT_ID} <= ids
    assert lock["host"]["host_version"] == "2.2.0"
    assert lock["assignments"][AGENT_ID] == [SKILL_ID]


def test_install_project_lockfile_is_reproducible(paths: Paths, tmp_path: Path) -> None:
    _skill(paths)
    _agent(paths)
    _enable_both(paths)
    project = tmp_path / "reprod"
    project.mkdir()

    assert runner.invoke(app, ["install", "--project", str(project)]).exit_code == 0
    first = (project / "gaara.lock").read_bytes()
    assert runner.invoke(app, ["install", "--project", str(project)]).exit_code == 0
    second = (project / "gaara.lock").read_bytes()

    assert first == second
    assert b"generated_at" not in first


PACKAGES = Path(__file__).resolve().parents[2] / "packages"


def test_profile_models_emitted_no_manifest_model(paths: Paths, monkeypatch) -> None:
    # The builtin pack declares NO model; the model comes from the profile's
    # ``models:`` map (or the host default). builtin/orchestrator's host id is
    # ``gaara-orchestrator``.
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    enabled = runner.invoke(app, ["agent", "enable", "builtin/orchestrator", "--yes"])
    assert enabled.exit_code == 0, enabled.stdout

    target = _host() / "agents" / "gaara-orchestrator.md"

    # No profile override: no model line is emitted at all.
    baseline = runner.invoke(app, ["install", "--host", "opencode"])
    assert baseline.exit_code == 0, baseline.stdout
    assert "model:" not in target.read_text(encoding="utf-8")

    # Profile ``models`` supplies the model at install time, no re-snapshot.
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "conforto.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: conforto\n"
        "  host: opencode\n"
        "agents:\n"
        "  builtin/orchestrator: {enabled: true}\n"
        "models:\n"
        "  builtin/orchestrator: acme/one\n",
        encoding="utf-8",
    )
    applied = runner.invoke(app, ["install", "--host", "opencode", "--profile", "conforto"])
    assert applied.exit_code == 0, applied.stdout
    assert "model: acme/one" in target.read_text(encoding="utf-8")
