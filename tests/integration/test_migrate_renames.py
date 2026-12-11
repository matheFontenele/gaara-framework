"""``gaara migrate`` rewrites renamed builtin skill ids in the active profile.

The pack rename (docs/planning/2026-12-11-skills-g-prefix.md) moved each default skill
to ``g-<agent>`` and merged the tester's two skills. This suite covers ``migrate``
moving old ids -> new ids in the active profile's skill toggles and assignment lists,
so an already-installed profile keeps working after the rename.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml
from typer.testing import CliRunner

from gaara import registry, resolver
from gaara.adapters import opencode
from gaara.cli import app
from gaara.paths import Paths, opencode_config_dir
from gaara.store import store_path

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"

_PROFILE = (
    "schema_version: 1\n"
    "profile:\n"
    "  name: default\n"
    "  host: opencode\n"
    "skills:\n"
    "  builtin/gaara-security: {enabled: true}\n"
    "  builtin/code-review: {enabled: true}\n"
    "assignments:\n"
    "  builtin/security:\n"
    "    skills: [builtin/gaara-security]\n"
    "  builtin/tester:\n"
    "    skills: [builtin/verification, builtin/test-strategy]\n"
)


def _write_profile(paths: Paths, name: str, body: str) -> Path:
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.yaml"
    path.write_text(body, encoding="utf-8")
    return path


_OLD_SKILL_ID = "builtin/gaara-security"


def _seed_stale_host_artifact(paths: Paths) -> Path:
    """Materialize + inventory-register a managed skill dir for an OLD renamed id."""
    host_id = opencode.host_id_for(_OLD_SKILL_ID, "skill")
    skill_dir = opencode_config_dir() / "skills" / host_id
    skill_dir.mkdir(parents=True, exist_ok=True)
    body = skill_dir / "SKILL.md"
    body.write_text("# old skill\n", encoding="utf-8")

    inventory = opencode.load_inventory(paths)
    inventory.entries.append(
        opencode.InventoryEntry(
            path=str(body),
            kind="skill",
            component_id=_OLD_SKILL_ID,
            host_id=host_id,
            content_sha256=hashlib.sha256(body.read_bytes()).hexdigest(),
            source_digest="sha256:" + "0" * 64,
            profile="default",
            generated_at="2026-01-01T00:00:00Z",
        )
    )
    opencode._save_inventory(paths, inventory)
    return skill_dir


def test_migrate_renames_skill_ids_in_toggles_and_assignments(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "renamed" in result.stdout

    profile = yaml.safe_load((paths.config / "profiles" / "default.yaml").read_text("utf-8"))
    assert profile["skills"]["builtin/g-security"] == {"enabled": True}
    assert profile["skills"]["builtin/g-reviewer"] == {"enabled": True}
    assert "builtin/gaara-security" not in profile["skills"]
    assert "builtin/code-review" not in profile["skills"]
    assert profile["assignments"]["builtin/security"]["skills"] == ["builtin/g-security"]
    assert profile["assignments"]["builtin/tester"]["skills"] == ["builtin/g-tester"]


def test_migrate_renames_is_idempotent(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0
    second = runner.invoke(app, ["migrate", "--yes"])
    assert second.exit_code == 0, second.stdout
    assert "nothing to migrate" in second.stdout


def test_migrate_renames_leaves_no_reference_missing(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0

    effective = resolver.resolve(paths, profile="default")
    missing = [d for d in effective.diagnostics if d.code == "reference_missing"]
    assert missing == []


def test_migrate_removes_stale_host_artifacts(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)
    skill_dir = _seed_stale_host_artifact(paths)

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "would remove host artifacts" in result.stdout
    assert "removed 1 stale host artifact(s)" in result.stdout

    assert not skill_dir.exists()
    inventory = opencode.load_inventory(paths)
    assert all(entry.component_id != _OLD_SKILL_ID for entry in inventory.entries)
    assert [d for d in opencode.inspect(paths) if d.component_id == _OLD_SKILL_ID] == []

    doctor = runner.invoke(app, ["doctor"])
    assert _OLD_SKILL_ID not in doctor.stdout


def test_migrate_stale_removal_is_idempotent(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)
    _seed_stale_host_artifact(paths)

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0
    second = runner.invoke(app, ["migrate", "--yes"])
    assert second.exit_code == 0, second.stdout
    assert "nothing to migrate" in second.stdout


_ORPHAN_OLD_ID = "builtin/debugging"
_DIGEST = "sha256:" + "b" * 64


def _seed_registry_record(paths: Paths, component_id: str, digest: str) -> Path:
    """Save a registry record for a (possibly renamed) id and materialize its snapshot dir."""
    registry.save(
        paths,
        registry.Component(id=component_id, kind="skill", name=component_id, digest=digest),
    )
    store = store_path(paths, digest)
    store.mkdir(parents=True, exist_ok=True)
    return store


def test_migrate_prunes_unreferenced_orphan_record(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)
    store = _seed_registry_record(paths, _ORPHAN_OLD_ID, _DIGEST)

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "pruned 1 stale record(s)" in result.stdout
    assert registry.load(paths, _ORPHAN_OLD_ID) is None
    assert not store.exists()


def test_migrate_keeps_referenced_old_record(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)  # references _OLD_SKILL_ID
    _seed_registry_record(paths, _OLD_SKILL_ID, _DIGEST)

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert registry.load(paths, _OLD_SKILL_ID) is not None
    assert "pruned" not in result.stdout


def test_migrate_keeps_record_referenced_by_non_active_profile(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    # Active profile references nothing; a *non-active* global profile still does.
    _write_profile(
        paths, "default", "schema_version: 1\nprofile:\n  name: default\n  host: opencode\n"
    )
    _write_profile(
        paths,
        "other",
        "schema_version: 1\n"
        "profile:\n  name: other\n  host: opencode\n"
        f"skills:\n  {_OLD_SKILL_ID}: {{enabled: true}}\n",
    )
    _seed_registry_record(paths, _OLD_SKILL_ID, _DIGEST)  # referenced by non-active profile
    _seed_registry_record(paths, _ORPHAN_OLD_ID, _DIGEST)  # unreferenced -> pruned

    result = runner.invoke(app, ["migrate", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert registry.load(paths, _OLD_SKILL_ID) is not None  # kept
    assert registry.load(paths, _ORPHAN_OLD_ID) is None  # pruned
    assert "pruned" in result.stdout


def test_migrate_keeps_shared_snapshot(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)
    shared = _seed_registry_record(paths, _ORPHAN_OLD_ID, _DIGEST)
    registry.save(
        paths,
        registry.Component(id="local/keep", kind="skill", name="keep", digest=_DIGEST),
    )

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0
    assert registry.load(paths, _ORPHAN_OLD_ID) is None
    assert registry.load(paths, "local/keep") is not None
    assert shared.exists()  # survivor shares the digest -> snapshot kept


def test_migrate_orphan_prune_is_idempotent(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    _write_profile(paths, "default", _PROFILE)
    _seed_registry_record(paths, _ORPHAN_OLD_ID, _DIGEST)

    assert runner.invoke(app, ["migrate", "--yes"]).exit_code == 0
    second = runner.invoke(app, ["migrate", "--yes"])
    assert second.exit_code == 0, second.stdout
    assert "nothing to migrate" in second.stdout
