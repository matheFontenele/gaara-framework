"""Removing an external skill must leave no profile/host residue.

Unassigning a skill from its last agent (with ``--apply``) disables it and removes its
host folder; ``skill remove`` purges every profile reference and reconciles the host so
``doctor``/``validate`` stay green without a destructive ``profile refresh``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaara import profiles, registry
from gaara.cli import EXIT_CONFLICT, app

runner = CliRunner()
PACKAGES = Path(__file__).resolve().parents[2] / "packages"


@pytest.fixture
def starter(paths, monkeypatch):
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    result = runner.invoke(app, ["init", "--starter"])
    assert result.exit_code == 0, result.stdout
    return paths


def _external_skill(tmp_path: Path, slug: str) -> Path:
    directory = tmp_path / slug
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {slug}\ndescription: skill externa de teste\n---\n\n# {slug}\n",
        encoding="utf-8",
    )
    return directory


def _host() -> Path:
    return Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])


def _doctor() -> str:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    return result.stdout


def _assert_profile_clean(paths, skill_id: str) -> None:
    profile = profiles.load_global(paths, "starter")
    assert skill_id not in profile.skills
    assert all(skill_id not in skills for skills in profile.assignments.values())


def test_external_skill_full_removal_restores_doctor(starter, tmp_path: Path) -> None:
    slug = "ext-clean-note"
    skill_id = f"local/{slug}"
    source = _external_skill(tmp_path, slug)

    added = runner.invoke(
        app, ["skill", "add", str(source), "--agent", "explorer", "--apply", "--yes"]
    )
    assert added.exit_code == 0, added.stdout
    assert "saúde: 100/100" in _doctor()

    removed = runner.invoke(
        app, ["agent", "skills", "remove", "builtin/explorer", skill_id, "--apply"]
    )
    assert removed.exit_code == 0, removed.stdout
    assert not (_host() / "skills" / slug).exists()
    _assert_profile_clean(starter, skill_id)
    out = _doctor()
    assert "saúde: 100/100" in out, out
    assert "content differs" not in out, out

    deleted = runner.invoke(app, ["skill", "remove", skill_id])
    assert deleted.exit_code == 0, deleted.stdout
    assert registry.load(starter, skill_id) is None
    assert not (_host() / "skills" / slug).exists()
    _assert_profile_clean(starter, skill_id)
    validate = runner.invoke(app, ["validate"])
    assert validate.exit_code == 0, validate.stdout
    assert "ok" in validate.stdout
    out = _doctor()
    assert "saúde: 100/100" in out, out
    assert "profile refresh" not in out, out


def test_two_agents_remove_one_keeps_other_then_last_cleans(starter, tmp_path: Path) -> None:
    slug = "ext-shared"
    skill_id = f"local/{slug}"
    source = _external_skill(tmp_path, slug)

    assert (
        runner.invoke(
            app, ["skill", "add", str(source), "--agent", "explorer", "--apply", "--yes"]
        ).exit_code
        == 0
    )
    assert (
        runner.invoke(
            app, ["agent", "skills", "add", "builtin/debugger", skill_id, "--apply", "--yes"]
        ).exit_code
        == 0
    )
    assert "saúde: 100/100" in _doctor()

    first = runner.invoke(
        app, ["agent", "skills", "remove", "builtin/explorer", skill_id, "--apply"]
    )
    assert first.exit_code == 0, first.stdout
    assert (_host() / "skills" / slug).exists()
    debugger = _host() / "agents" / "gaara-debugger.md"
    assert f'resource: "{slug}"' in debugger.read_text(encoding="utf-8")
    assert "saúde: 100/100" in _doctor()

    last = runner.invoke(
        app, ["agent", "skills", "remove", "builtin/debugger", skill_id, "--apply"]
    )
    assert last.exit_code == 0, last.stdout
    assert not (_host() / "skills" / slug).exists()
    _assert_profile_clean(starter, skill_id)
    assert "saúde: 100/100" in _doctor()


def test_skill_remove_still_refuses_active_assignment(starter, tmp_path: Path) -> None:
    slug = "ext-active"
    skill_id = f"local/{slug}"
    source = _external_skill(tmp_path, slug)
    assert (
        runner.invoke(
            app, ["skill", "add", str(source), "--agent", "explorer", "--apply", "--yes"]
        ).exit_code
        == 0
    )

    refused = runner.invoke(app, ["skill", "remove", skill_id])
    assert refused.exit_code == EXIT_CONFLICT, refused.stdout
    assert "builtin/explorer" in refused.stdout
    assert registry.load(starter, skill_id) is not None
    assert (_host() / "skills" / slug).exists()


def test_skill_remove_force_purges_profile_and_host(starter, tmp_path: Path) -> None:
    slug = "ext-forced"
    skill_id = f"local/{slug}"
    source = _external_skill(tmp_path, slug)
    assert (
        runner.invoke(
            app, ["skill", "add", str(source), "--agent", "explorer", "--apply", "--yes"]
        ).exit_code
        == 0
    )

    forced = runner.invoke(app, ["skill", "remove", skill_id, "--force"])
    assert forced.exit_code == 0, forced.stdout
    _assert_profile_clean(starter, skill_id)
    assert not (_host() / "skills" / slug).exists()
    explorer = (_host() / "agents" / "gaara-explorer.md").read_text(encoding="utf-8")
    assert f'resource: "{slug}"' not in explorer
    validate = runner.invoke(app, ["validate"])
    assert validate.exit_code == 0, validate.stdout
    assert "saúde: 100/100" in _doctor()
