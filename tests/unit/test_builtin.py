"""Builtin ``packages/`` discovery (docs/SPEC.md §2.1)."""

from __future__ import annotations

from pathlib import Path

from gaara import builtin
from gaara.discovery import discover
from gaara.models import Provenance, Scope


def _agent(directory: Path, *, name: str = "Meu Agente") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "agent.yaml").write_text(
        f"schema_version: 1\nname: {name}\ndescription: teste\n", encoding="utf-8"
    )
    (directory / "PROMPT.md").write_text("# Agent\n", encoding="utf-8")
    return directory


def _skill(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text("# Minha Skill\n\nDescricao.\n", encoding="utf-8")
    return directory


def test_package_root_unset(monkeypatch):
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    assert builtin.package_root() is None


def test_package_root_missing_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(tmp_path / "nope"))
    assert builtin.package_root() is None


def test_package_root_set(monkeypatch, tmp_path):
    root = tmp_path / "packages"
    root.mkdir()
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(root))
    assert builtin.package_root() == root


def test_package_root_env_wins_over_bundled(monkeypatch, tmp_path):
    env_root = tmp_path / "packages"
    env_root.mkdir()
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(env_root))
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", bundled)
    assert builtin.package_root() == env_root


def test_package_root_falls_back_to_bundled(monkeypatch, tmp_path):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", bundled)
    assert builtin.package_root() == bundled


def test_package_root_none_when_bundled_absent(monkeypatch, tmp_path):
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", tmp_path / "absent")
    assert builtin.package_root() is None


def test_package_root_env_not_dir_falls_back_to_bundled(monkeypatch, tmp_path):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(tmp_path / "nope"))
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", bundled)
    assert builtin.package_root() == bundled


def test_package_root_env_not_dir_and_no_bundled(monkeypatch, tmp_path):
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(tmp_path / "nope"))
    monkeypatch.setattr(builtin, "_BUNDLED_ROOT", tmp_path / "absent")
    assert builtin.package_root() is None


def test_discover_builtins(monkeypatch, tmp_path, paths):
    root = tmp_path / "packages"
    _agent(root / "agents" / "meu-agente")
    _skill(root / "skills" / "minha-skill")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(root))

    result = discover(paths)

    for component_id in ("builtin/meu-agente", "builtin/minha-skill"):
        candidate = result.get(component_id)
        assert candidate is not None, component_id
        assert candidate.origin == "builtin"
        assert candidate.scope is Scope.global_
        assert candidate.provenance is Provenance.user_authored


def test_no_builtins_when_unset(monkeypatch, paths):
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    _skill(paths.skills_dir / "local-skill")

    result = discover(paths)

    assert all(candidate.origin != "builtin" for candidate in result.candidates)
    assert result.get("local/local-skill") is not None


def test_builtin_and_local_coexist(monkeypatch, tmp_path, paths):
    root = tmp_path / "packages"
    _agent(root / "agents" / "foo")
    _agent(paths.agents_dir / "foo")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(root))

    result = discover(paths)

    assert result.get("builtin/foo") is not None
    assert result.get("local/foo") is not None
    assert all(issue.code != "id_collision" for issue in result.issues)


def test_duplicate_builtin_slug_collides(monkeypatch, tmp_path, paths):
    root = tmp_path / "packages"
    _agent(root / "agents" / "foo")
    _skill(root / "skills" / "foo")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(root))

    result = discover(paths)

    assert any(issue.code == "id_collision" for issue in result.issues)
