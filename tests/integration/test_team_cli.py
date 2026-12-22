"""Team presets + ``gaara team list/show/apply`` (plan F4).

Hermetic: builtin pack pointed at the repo ``packages/`` and every GAARA dir
isolated under a temp HOME by the shared ``paths`` fixture.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gaara import profiles, registry, resolver
from gaara.cli import app
from gaara.models import ProfileModel
from gaara.paths import Paths

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
PROFILES_DIR = PACKAGES / "profiles"

PRESET_AGENTS = {
    "basic-team": {
        "builtin/orchestrator",
        "builtin/explorer",
        "builtin/implementer",
        "builtin/security",
        "builtin/tester",
    },
    "development-team": {
        "builtin/orchestrator",
        "builtin/explorer",
        "builtin/architect",
        "builtin/implementer",
        "builtin/tester",
        "builtin/reviewer",
        "builtin/security",
        "builtin/git-manager",
        "builtin/debugger",
    },
    "full-stack-team": {
        "builtin/orchestrator",
        "builtin/explorer",
        "builtin/architect",
        "builtin/designer",
        "builtin/implementer",
        "builtin/tester",
        "builtin/reviewer",
        "builtin/debugger",
        "builtin/security",
        "builtin/docs-writer",
        "builtin/git-manager",
    },
    "security-audit-team": {
        "builtin/orchestrator",
        "builtin/explorer",
        "builtin/researcher",
        "builtin/security",
        "builtin/reviewer",
        "builtin/debugger",
    },
    "starter": {
        "builtin/orchestrator",
        "builtin/explorer",
        "builtin/implementer",
        "builtin/security",
        "builtin/tester",
        "builtin/researcher",
        "builtin/reviewer",
        "builtin/designer",
        "builtin/debugger",
        "builtin/docs-writer",
    },
}

CATALOG_IDS = {
    *(f"builtin/{path.name}" for path in (PACKAGES / "agents").iterdir() if path.is_dir()),
    *(f"builtin/{path.name}" for path in (PACKAGES / "skills").iterdir() if path.is_dir()),
}


def _packages_env(monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))


def test_shipped_presets_are_consistent() -> None:
    paths = sorted(PROFILES_DIR.glob("*.yaml"))
    assert {path.stem for path in paths} == set(PRESET_AGENTS)

    for path in paths:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        model = ProfileModel.model_validate(data)
        assert model.profile.name == path.stem

        assert set(model.agents) == PRESET_AGENTS[path.stem]
        referenced = set(model.agents) | set(model.skills) | set(model.assignments)
        for entry in model.assignments.values():
            referenced.update(entry.skills)
        assert referenced <= CATALOG_IDS, (path.name, referenced - CATALOG_IDS)
        assert all(component_id.startswith("builtin/") for component_id in referenced)

        for agent_id, toggle in model.agents.items():
            if not toggle.enabled:
                continue
            slug = agent_id.split("/", 1)[1]
            skill_id = f"builtin/g-{slug}"
            assert skill_id in model.skills and model.skills[skill_id].enabled, (path.name, slug)
            assert skill_id in model.assignments[agent_id].skills, (path.name, slug)

        if path.stem == "starter":
            assert model.profile.category is None
            continue
        assert "policy" in data
        assert "models" not in data
        assert model.profile.category, path.name


def test_team_list_shows_presets_with_starter_marker(paths: Paths, monkeypatch) -> None:
    """Current presets are listed; ``basic-team`` has the initial marker; ``--all`` adds starter."""
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "list"])
    assert result.exit_code == 0, result.stdout
    out = re.sub(r"\s+", " ", result.stdout)
    assert not any(re.match(r"\s*[│|]?\s*starter\b", line) for line in result.stdout.splitlines())
    for name in PRESET_AGENTS:
        if name != "starter":
            assert name in out
    assert "(sem descrição)" not in out
    assert "basic-team *" in out
    assert "starter *" not in out
    assert "(legado)" not in out

    everything = runner.invoke(app, ["team", "list", "--all"])
    assert everything.exit_code == 0, everything.stdout
    all_out = re.sub(r"\s+", " ", everything.stdout)
    assert any(re.match(r"\s*[│|]?\s*starter\b", line) for line in everything.stdout.splitlines())
    assert "starter *" not in all_out
    assert "(sem descrição)" in all_out
    assert "(legado)" in all_out


def test_team_list_json(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "list", "--json"])
    assert result.exit_code == 0, result.stdout
    payload = json.loads(result.stdout)
    by_name = {item["name"]: item for item in payload}
    assert set(by_name) == set(PRESET_AGENTS) - {"starter"}
    development = by_name["development-team"]
    assert set(development) == {"name", "description", "category", "agents", "skills", "count"}
    assert development["count"] == 9
    assert development["category"] == "development"
    assert "builtin/architect" in development["agents"]
    assert "builtin/debugger" in development["agents"]
    assert "builtin/g-architect" in development["skills"]
    assert "builtin/g-debugger" in development["skills"]
    assert by_name["basic-team"]["category"] == "essential"
    assert by_name["full-stack-team"]["category"] == "full-stack"
    assert by_name["security-audit-team"]["category"] == "security"
    assert "builtin/tester" not in by_name["security-audit-team"]["agents"]
    assert "builtin/debugger" in by_name["security-audit-team"]["agents"]
    assert "legacy" not in by_name["basic-team"]

    everything = runner.invoke(app, ["team", "list", "--json", "--all"])
    assert everything.exit_code == 0, everything.stdout
    all_by_name = {item["name"]: item for item in json.loads(everything.stdout)}
    assert set(all_by_name) == set(PRESET_AGENTS)
    assert all_by_name["starter"]["description"] == "(sem descrição)"
    assert all_by_name["starter"]["category"] is None
    assert all_by_name["starter"]["legacy"] is True


def test_team_show_development_team(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "show", "development-team"])
    assert result.exit_code == 0, result.stdout
    out = re.sub(r"\s+", " ", result.stdout)
    for agent_id in PRESET_AGENTS["development-team"]:
        assert agent_id in out
    assert "development" in out
    assert "builtin/architect" in out
    assert "builtin/debugger" in out
    assert "builtin/git-manager" in out
    assert "engineering" in out
    assert "quality" in out
    assert "security" in out
    assert "builtin/g-architect" in out


def test_team_show_starter_has_no_category(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "show", "starter"])
    assert result.exit_code == 0, result.stdout
    assert "(sem categoria)" in result.stdout


def test_team_show_unknown_preset(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "show", "nope"])
    assert result.exit_code == 1, result.stdout
    assert "available" in result.stdout.lower() or "dispon" in result.stdout.lower()


def test_team_show_uncategorized_agent_falls_back_to_community(
    paths: Paths, monkeypatch, tmp_path: Path
) -> None:
    pack = tmp_path / "pack"
    (pack / "profiles").mkdir(parents=True)
    (pack / "profiles" / "custom.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: custom\n"
        "  host: opencode\n"
        "  description: preset local\n"
        "agents:\n"
        "  local/sem-categoria:\n"
        "    enabled: true\n",
        encoding="utf-8",
    )
    agent = paths.agents_dir / "sem-categoria"
    agent.mkdir(parents=True)
    (agent / "agent.yaml").write_text(
        "schema_version: 1\n"
        "name: Sem Categoria\n"
        "description: agente sem categoria\n"
        "prompt: PROMPT.md\n",
        encoding="utf-8",
    )
    (agent / "PROMPT.md").write_text("# Agent\n", encoding="utf-8")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(pack))

    result = runner.invoke(app, ["team", "show", "custom"])
    assert result.exit_code == 0, result.stdout
    out = re.sub(r"\s+", " ", result.stdout)
    assert "local/sem-categoria" in out
    assert "community" in out


def test_team_apply_dry_run_writes_nothing(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(
        app, ["team", "apply", "development-team", "--name", "meu-dev", "--dry-run"]
    )
    assert result.exit_code == 0, result.stdout
    assert "meu-dev" in result.stdout
    assert "development-team" in result.stdout
    assert not profiles.global_profile_path(paths, "meu-dev").exists()
    assert registry.list_components(paths) == []
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME


def test_team_apply_non_tty_without_yes_writes_nothing(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "apply", "development-team", "--name", "meu-dev"])
    assert result.exit_code == 0, result.stdout
    assert "pass --yes" in result.stdout
    assert not profiles.global_profile_path(paths, "meu-dev").exists()


def test_team_apply_creates_profile_and_snapshots_builtins(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "apply", "development-team", "--name", "meu-dev", "--yes"])
    assert result.exit_code == 0, result.stdout

    target = profiles.global_profile_path(paths, "meu-dev")
    assert target.is_file()
    profile = profiles.load_global(paths, "meu-dev")
    assert set(profile.agents) == PRESET_AGENTS["development-team"]
    assert all(profile.agents.values())
    assert set(profile.skills) == {
        f"builtin/g-{slug}"
        for slug in (
            "orchestrator",
            "explorer",
            "architect",
            "implementer",
            "tester",
            "reviewer",
            "security",
            "git-manager",
            "debugger",
        )
    }
    assert profile.assignments["builtin/architect"] == ["builtin/g-architect"]
    assert profile.category == "development"
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME

    record = registry.load(paths, "builtin/architect")
    assert record is not None and record.digest is not None
    assert record.audit_status in {
        "audited_no_findings",
        "audited_with_findings",
        "approved_by_user",
    }
    assert registry.load(paths, "builtin/g-architect") is not None
    assert "gaara profile use meu-dev" in result.stdout
    assert "gaara install" in result.stdout

    # Nothing was materialized into the host.
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    assert not (host / "agents").exists()
    assert not (host / "skills").exists()

    shown = runner.invoke(app, ["profile", "show", "meu-dev"])
    assert shown.exit_code == 0, shown.stdout


def test_team_apply_conflict_preserves_existing_file(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    first = runner.invoke(app, ["team", "apply", "development-team", "--name", "meu-dev", "--yes"])
    assert first.exit_code == 0, first.stdout
    target = profiles.global_profile_path(paths, "meu-dev")
    before = target.read_text(encoding="utf-8")

    second = runner.invoke(app, ["team", "apply", "basic-team", "--name", "meu-dev"])
    assert second.exit_code == 5, second.stdout
    assert "profile already exists" in second.stdout
    assert target.read_text(encoding="utf-8") == before


def test_team_apply_invalid_name_is_usage_error(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "apply", "development-team", "--name", "Meu Dev", "--yes"])
    assert result.exit_code == 1, result.stdout
    assert not (paths.config / "profiles" / "Meu Dev.yaml").exists()


def test_team_apply_unknown_preset_is_usage_error(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "apply", "nope", "--name", "meu-dev", "--yes"])
    assert result.exit_code == 1, result.stdout
    assert not profiles.global_profile_path(paths, "meu-dev").exists()


def test_team_apply_then_use_install_doctor_is_clean(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    applied = runner.invoke(
        app, ["team", "apply", "development-team", "--name", "meu-dev", "--yes"]
    )
    assert applied.exit_code == 0, applied.stdout
    assert runner.invoke(app, ["profile", "use", "meu-dev"]).exit_code == 0

    installed = runner.invoke(app, ["install"])
    assert installed.exit_code == 0, installed.stdout
    checked = runner.invoke(app, ["doctor"])
    assert checked.exit_code == 0, checked.stdout
    assert "problemas: 0" in re.sub(r"\s+", " ", checked.stdout)


def test_team_use_creates_and_activates_the_preset_name(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "use", "basic-team"])
    assert result.exit_code == 0, result.stdout

    target = profiles.global_profile_path(paths, "basic-team")
    assert target.is_file()
    assert target.read_bytes() == (PROFILES_DIR / "basic-team.yaml").read_bytes()
    assert profiles.get_active(paths) == "basic-team"
    created = profiles.load_global(paths, "basic-team")
    assert set(created.agents) == PRESET_AGENTS["basic-team"]
    assert "created basic-team from basic-team: 5 agents/5 skills" in result.stdout
    assert "active profile: basic-team" in result.stdout
    # Builtins were snapshotted so a later `gaara install` can materialize them.
    assert registry.load(paths, "builtin/orchestrator") is not None
    # `team use` never materializes into the host.
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    assert not (host / "agents").exists()


def test_team_use_keeps_an_existing_customized_profile(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    profile = profiles.create(paths, "basic-team")
    profile.agents = {"builtin/orchestrator": True, "builtin/explorer": False}
    profile.skills = {"builtin/g-orchestrator": True}
    profiles.save_global(paths, profile)
    target = profiles.global_profile_path(paths, "basic-team")
    before = target.read_bytes()

    result = runner.invoke(app, ["team", "use", "basic-team"])
    assert result.exit_code == 0, result.stdout
    assert target.read_bytes() == before
    assert profiles.load_global(paths, "basic-team").agents["builtin/explorer"] is False
    assert profiles.get_active(paths) == "basic-team"
    assert registry.list_components(paths) == []
    assert "created" not in result.stdout
    assert "active profile: basic-team" in result.stdout


def test_team_use_already_active_is_a_no_op(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    first = runner.invoke(app, ["team", "use", "basic-team"])
    assert first.exit_code == 0, first.stdout
    target = profiles.global_profile_path(paths, "basic-team")
    before = target.read_bytes()

    again = runner.invoke(app, ["team", "use", "basic-team"])
    assert again.exit_code == 0, again.stdout
    assert target.read_bytes() == before
    assert profiles.get_active(paths) == "basic-team"
    assert "created" not in again.stdout
    assert "active profile: basic-team" in again.stdout


def test_team_use_unknown_preset_is_usage_error(paths: Paths, monkeypatch) -> None:
    _packages_env(monkeypatch)
    result = runner.invoke(app, ["team", "use", "nope"])
    assert result.exit_code == 1, result.stdout
    assert "preset not found" in result.stdout
    assert "available" in result.stdout.lower()
    assert profiles.list_global(paths) == []


def test_team_use_invalid_name_is_validation_error(
    paths: Paths, monkeypatch, tmp_path: Path
) -> None:
    pack = tmp_path / "pack"
    (pack / "profiles").mkdir(parents=True)
    (pack / "profiles" / "Meu Dev.yaml").write_text(
        "schema_version: 1\nprofile:\n  name: Meu Dev\n  host: opencode\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(pack))

    result = runner.invoke(app, ["team", "use", "Meu Dev"])
    assert result.exit_code == 2, result.stdout
    assert profiles.list_global(paths) == []
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME


def test_team_use_unknown_components_is_validation_error(
    paths: Paths, monkeypatch, tmp_path: Path
) -> None:
    pack = tmp_path / "pack"
    (pack / "profiles").mkdir(parents=True)
    (pack / "profiles" / "broken.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: broken\n"
        "  host: opencode\n"
        "agents:\n"
        "  local/missing:\n"
        "    enabled: true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(pack))

    result = runner.invoke(app, ["team", "use", "broken"])
    assert result.exit_code == 2, result.stdout
    assert "unknown components" in result.stdout
    assert not profiles.global_profile_path(paths, "broken").exists()
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME


def _seed_profile(
    paths: Paths, name: str, *, description: str = "original", category: str = "development"
) -> profiles.Profile:
    profile = profiles.create(paths, name, description=description)
    profile.category = category
    profile.agents = {"builtin/orchestrator": True, "builtin/explorer": False}
    profile.skills = {"builtin/g-orchestrator": True}
    profile.assignments = {"builtin/orchestrator": ["builtin/g-orchestrator"]}
    profiles.save_global(paths, profile)
    return profile


def test_team_save_copies_active_profile(paths: Paths) -> None:
    base = _seed_profile(paths, "base")
    other = _seed_profile(paths, "other", description="other")
    assert other.name == "other"
    profiles.set_active(paths, "base")
    base_path = profiles.global_profile_path(paths, "base")
    other_path = profiles.global_profile_path(paths, "other")
    before_base = base_path.read_bytes()
    before_other = other_path.read_bytes()

    result = runner.invoke(app, ["team", "save", "custom"])
    assert result.exit_code == 0, result.stdout
    target = profiles.global_profile_path(paths, "custom")
    assert target.is_file()
    saved = profiles.load_global(paths, "custom")
    assert saved.agents == base.agents
    assert saved.skills == base.skills
    assert saved.assignments == base.assignments
    assert saved.policy == base.policy
    assert base_path.read_bytes() == before_base
    assert other_path.read_bytes() == before_other
    assert profiles.get_active(paths) == "base"
    assert "saved" in result.stdout and "custom" in result.stdout and "from base" in result.stdout
    assert "1 agents/1 skills" in result.stdout

    listing = runner.invoke(app, ["profile", "list"])
    assert listing.exit_code == 0, listing.stdout
    assert "base" in listing.stdout and "custom" in listing.stdout


def test_team_save_keeps_category_and_applies_description(paths: Paths) -> None:
    _seed_profile(paths, "base", description="original", category="development")
    profiles.set_active(paths, "base")

    result = runner.invoke(app, ["team", "save", "custom", "--description", "minha equipe"])
    assert result.exit_code == 0, result.stdout
    saved = profiles.load_global(paths, "custom")
    assert saved.category == "development"
    assert saved.description == "minha equipe"

    kept = runner.invoke(app, ["team", "save", "custom2"])
    assert kept.exit_code == 0, kept.stdout
    saved2 = profiles.load_global(paths, "custom2")
    assert saved2.category == "development"
    assert saved2.description == "original"


def test_team_save_refuses_existing_name(paths: Paths) -> None:
    _seed_profile(paths, "base")
    profiles.set_active(paths, "base")
    target = profiles.global_profile_path(paths, "base")
    before = target.read_bytes()

    existing = runner.invoke(app, ["team", "save", "base"])
    assert existing.exit_code == 5, existing.stdout
    assert "profile already exists" in existing.stdout
    assert target.read_bytes() == before

    other_path = profiles.profiles_dir(paths).joinpath("Other.yaml")
    other_path.write_text("schema_version: 1\nprofile:\n  name: Other\n", encoding="utf-8")
    before_other = other_path.read_bytes()
    case_collision = runner.invoke(app, ["team", "save", "other"])
    assert case_collision.exit_code == 5, case_collision.stdout
    assert "profile already exists" in case_collision.stdout
    # Windows filesystems are case-insensitive: other.yaml is the same file as Other.yaml.
    assert other_path.read_bytes() == before_other
    assert set(profiles.list_global(paths)) == {"base", "Other"}


def test_team_save_invalid_name_is_validation_error(paths: Paths) -> None:
    result = runner.invoke(app, ["team", "save", "Meu Dev"])
    assert result.exit_code == 2, result.stdout
    assert "invalid" in result.stdout.lower()
    assert "pydantic" not in result.stdout.lower()
    assert not (paths.config / "profiles" / "Meu Dev.yaml").exists()
    assert profiles.list_global(paths) == []


def test_team_save_default_active_profile_without_file(paths: Paths) -> None:
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME

    result = runner.invoke(app, ["team", "save", "custom"])
    assert result.exit_code == 0, result.stdout
    target = profiles.global_profile_path(paths, "custom")
    assert target.is_file()
    saved = profiles.load_global(paths, "custom")
    assert saved.name == "custom"
    assert saved.agents == {}
    assert saved.skills == {}
    assert saved.category is None
    assert not profiles.global_profile_path(paths, profiles.DEFAULT_PROFILE_NAME).exists()
    assert profiles.get_active(paths) == profiles.DEFAULT_PROFILE_NAME
    assert "from default: 0 agents/0 skills" in result.stdout

    used = runner.invoke(app, ["profile", "use", "custom"])
    assert used.exit_code == 0, used.stdout


@pytest.mark.parametrize(
    "preset", ["basic-team", "development-team", "full-stack-team", "security-audit-team"]
)
def test_presets_reference_only_resolvable_catalog_ids(
    paths: Paths, monkeypatch, preset: str
) -> None:
    _packages_env(monkeypatch)
    known = resolver.known_components(paths)
    data = yaml.safe_load((PROFILES_DIR / f"{preset}.yaml").read_text(encoding="utf-8"))
    model = ProfileModel.model_validate(data)
    referenced = set(model.agents) | set(model.skills) | set(model.assignments)
    for entry in model.assignments.values():
        referenced.update(entry.skills)
    assert referenced <= set(known), referenced - set(known)
