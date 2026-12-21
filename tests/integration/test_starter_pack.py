"""Phase 6 starter pack: the builtin agents, skills, and the starter profile.

Loads every owned component through the real `manifest.load_agent`/`load_skill`
validators (so they must pass the strict Pydantic models) and asserts the profile's
mandatory skill assignments. ``builtin/g-security`` is provided by another lane,
so the profile is only checked to *reference* it — we never load that directory here.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml
from typer.testing import CliRunner

from gaara import builtin, manifest, profiles, registry
from gaara.cli import app
from gaara.models import OFFICIAL_TAGS, ProfileModel
from gaara.paths import opencode_config_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"

# Author-environment model ids that must never appear in shipped or source files.
# Assembled from fragments so this guard does not match its own bytes.
FORBIDDEN_IDS = ("9" + "router", "Alu" + "com", "lite-" + "models")

AGENT_SLUGS = (
    "orchestrator",
    "explorer",
    "implementer",
    "security",
    "tester",
    "researcher",
    "reviewer",
    "designer",
    "debugger",
    "docs-writer",
)
# Owned by this lane; `g-security` is another lane's content and is not loaded.
SKILL_SLUGS = (
    "g-orchestrator",
    "g-explorer",
    "g-implementer",
    "g-tester",
    "g-researcher",
    "g-reviewer",
    "g-designer",
    "g-debugger",
    "g-docs-writer",
)
SECURITY_SKILL = "builtin/g-security"

MANDATORY_ASSIGNMENTS = {
    "builtin/orchestrator": ["builtin/g-orchestrator"],
    "builtin/explorer": ["builtin/g-explorer"],
    "builtin/implementer": ["builtin/g-implementer"],
    "builtin/security": [SECURITY_SKILL],
    "builtin/tester": ["builtin/g-tester"],
    "builtin/researcher": ["builtin/g-researcher"],
    "builtin/reviewer": ["builtin/g-reviewer"],
    "builtin/designer": ["builtin/g-designer"],
    "builtin/debugger": ["builtin/g-debugger"],
    "builtin/docs-writer": ["builtin/g-docs-writer"],
}


def test_agents_load_and_validate() -> None:
    assert len(AGENT_SLUGS) == 10
    for slug in AGENT_SLUGS:
        directory = PACKAGES / "agents" / slug
        meta = manifest.load_agent(directory)
        assert meta.manifest is not None
        assert meta.manifest.id == f"builtin/{slug}"
        assert set(meta.tags) <= OFFICIAL_TAGS, meta.tags
        assert meta.manifest.model is None, slug
        assert (directory / meta.entrypoint).is_file(), meta.entrypoint


def test_pack_declares_no_model() -> None:
    """The builtin pack never pins a model — it comes from the profile/host (SPEC §8.1)."""
    for slug in AGENT_SLUGS:
        meta = manifest.load_agent(PACKAGES / "agents" / slug)
        assert meta.manifest is not None
        assert meta.manifest.model is None, slug

    # Author-environment model ids must not leak into the shipped pack, the
    # framework source, or the test suite. Tokens are assembled from fragments so
    # this guard file itself does not trip the scan (there is no exceptions list).
    for root in (PACKAGES, REPO_ROOT / "src", REPO_ROOT / "tests"):
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            for token in FORBIDDEN_IDS:
                assert token not in text, (path, token)


def test_skills_load_and_validate() -> None:
    assert len(SKILL_SLUGS) == 9  # + g-security (other lane) = 10 in the profile
    for slug in SKILL_SLUGS:
        directory = PACKAGES / "skills" / slug
        meta = manifest.load_skill(directory)
        assert meta.manifest is not None
        assert meta.manifest.id == f"builtin/{slug}"
        assert set(meta.tags) <= OFFICIAL_TAGS, meta.tags
        assert (directory / meta.entrypoint).is_file(), meta.entrypoint


def test_starter_profile_references_and_assignments() -> None:
    data = yaml.safe_load((PACKAGES / "profiles" / "starter.yaml").read_text("utf-8"))
    profile = ProfileModel.model_validate(data)

    assert profile.profile.name == "starter"
    assert profile.profile.host == "opencode"

    # 10 agents enabled, 10 skills enabled (9 owned + g-security from another lane).
    assert set(profile.agents) == {f"builtin/{slug}" for slug in AGENT_SLUGS}
    assert len(profile.skills) == 10
    assert SECURITY_SKILL in profile.skills

    # The mandatory assignment map, exactly, and every referenced id is builtin/*.
    assignments = {agent: entry.skills for agent, entry in profile.assignments.items()}
    assert assignments == MANDATORY_ASSIGNMENTS

    referenced = {*profile.agents, *profile.skills, *profile.assignments}
    for skills in assignments.values():
        referenced.update(skills)
    for component_id in referenced:
        assert component_id.startswith("builtin/"), component_id


def test_install_never_copies_the_shipped_profile(paths, monkeypatch) -> None:
    """Criterion 18: the shipped profile is only obtained via ``profile refresh``."""
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    runner = CliRunner()
    profiles_dir = paths.config / "profiles"

    applied = runner.invoke(app, ["install"])
    assert applied.exit_code == 0, applied.stdout
    assert not (profiles_dir / "starter.yaml").exists(), "install must not copy the shipped profile"

    refreshed = runner.invoke(app, ["profile", "refresh", "starter", "--yes"])
    assert refreshed.exit_code == 0, refreshed.stdout
    assert (profiles_dir / "starter.yaml").is_file()


def _host_files() -> set[Path]:
    root = opencode_config_dir()
    return {path.relative_to(root) for path in root.rglob("*") if path.is_file()}


def test_init_starter_provisions_bundle(paths, monkeypatch) -> None:
    """Clean HOME → one command activates ``basic-team`` (5 agents + 5 skills) hosted."""
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    runner = CliRunner()

    result = runner.invoke(app, ["init", "--starter"])
    assert result.exit_code == 0, result.stdout
    assert profiles.get_active(paths) == "basic-team"
    assert "basic-team" in result.stdout
    assert "5 agents + 5 skills" in re.sub(r"\s+", " ", result.stdout)

    # `init --starter` itself must materialize the host, not just `install`.
    files = _host_files()
    assert any(path.parts and path.parts[0] == "agents" for path in files)
    assert any(path.parts and path.parts[0] == "skills" for path in files)

    records = registry.list_components(paths)
    assert len(records) == 10
    assert sum(1 for c in records if c.kind == "agent") == 5
    assert sum(1 for c in records if c.kind == "skill") == 5

    # The active profile is a copy of the shipped basic-team; the legacy starter is
    # never copied into the user config.
    assert (paths.config / "profiles" / "basic-team.yaml").is_file()
    assert not (paths.config / "profiles" / "starter.yaml").exists()

    installed = runner.invoke(app, ["install", "--host", "opencode"])
    assert installed.exit_code == 0, installed.stdout
    assert _host_files() == files

    checked = runner.invoke(app, ["doctor"])
    assert checked.exit_code == 0, checked.stdout
    assert "problemas: 0" in re.sub(r"\s+", " ", checked.stdout)


def test_init_starter_is_idempotent(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    runner = CliRunner()

    first = runner.invoke(app, ["init", "--starter"])
    assert first.exit_code == 0, first.stdout
    digests = {c.id: c.digest for c in registry.list_components(paths)}
    audits = {c.id: c.audited_at for c in registry.list_components(paths)}
    files = _host_files()

    second = runner.invoke(app, ["init", "--starter"])
    assert second.exit_code == 0, second.stdout
    assert {c.id: c.digest for c in registry.list_components(paths)} == digests
    # Digest equality can't detect a re-snapshot (content-addressed → same digest);
    # the audit timestamp proves the second run did not re-audit.
    assert {c.id: c.audited_at for c in registry.list_components(paths)} == audits
    assert _host_files() == files


def test_init_without_starter_creates_only_default(paths) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0, result.stdout
    assert profiles.get_active(paths) == "default"
    assert sorted(p.name for p in (paths.config / "profiles").glob("*.yaml")) == ["default.yaml"]
    default = profiles.load_global(paths, "default")
    assert default.agents == {} and default.skills == {}
    assert registry.list_components(paths) == []


def test_init_starter_without_pack_hints_repo_pack(paths, monkeypatch) -> None:
    """No override and no bundled pack (dev tree) → hint points at the repo pack."""
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", Path("/nonexistent/gaara-pack"))

    result = CliRunner().invoke(app, ["init", "--starter"])
    assert result.exit_code == 2, result.stdout  # EXIT_VALIDATION
    assert "GAARA_PACKAGES_HOME=<repo>/packages" in result.stdout
    assert "starter pack root not found" in result.stdout


def test_init_starter_reports_bad_packages_home(paths, monkeypatch, tmp_path) -> None:
    """A GAARA_PACKAGES_HOME that is not a directory is shown as the cause."""
    bogus = tmp_path / "not-a-dir"
    bogus.write_text("x", encoding="utf-8")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(bogus))

    result = CliRunner().invoke(app, ["init", "--starter"])
    assert result.exit_code == 2, result.stdout  # EXIT_VALIDATION
    assert "GAARA_PACKAGES_HOME is not a directory" in result.stdout
    assert "not-a-dir" in result.stdout
    assert "GAARA_PACKAGES_HOME=<repo>/packages" in result.stdout
