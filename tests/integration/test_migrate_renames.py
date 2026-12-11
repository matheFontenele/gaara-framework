"""``gaara migrate`` rewrites renamed builtin skill ids in the active profile.

The pack rename (docs/planning/2026-12-11-skills-g-prefix.md) moved each default skill
to ``g-<agent>`` and merged the tester's two skills. This suite covers ``migrate``
moving old ids -> new ids in the active profile's skill toggles and assignment lists,
so an already-installed profile keeps working after the rename.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from typer.testing import CliRunner

from gaara import resolver
from gaara.cli import app
from gaara.paths import Paths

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
