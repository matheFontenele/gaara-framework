"""Global/project profile load, list, save (docs/SPEC.md §8)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from gaara import profiles
from gaara.models import Policy, PolicyLimits
from gaara.paths import Paths
from gaara.profiles import Profile, ProfileError


def _profile(**overrides: object) -> Profile:
    base: dict[str, object] = {
        "name": "default",
        "description": None,
        "host": "opencode",
        "agents": {},
        "skills": {},
        "assignments": {},
        "policy": Policy(),
        "scope": "global",
        "path": None,
    }
    base.update(overrides)
    return Profile(**base)  # type: ignore[arg-type]


def test_default_profile(paths: Paths) -> None:
    profile = profiles.default_profile()
    assert profile.name == "default"
    assert profile.description is None
    assert profile.host == "opencode"
    assert profile.agents == {}
    assert profile.skills == {}
    assert profile.assignments == {}
    assert profile.policy == Policy()
    assert profile.scope == "global"
    assert profile.path is None


def test_save_then_load_roundtrip(paths: Paths) -> None:
    original = _profile(
        description="um perfil",
        agents={"builtin/orchestrator": True},
        skills={"local/my-skill": True, "local/off": False},
        assignments={"builtin/orchestrator": ["local/my-skill"]},
        policy=Policy(strict=True, limits=PolicyLimits(max_files=100)),
    )
    profiles.save_global(paths, original)

    path = profiles.global_profile_path(paths, "default")
    assert path.is_file()

    loaded = profiles.load_global(paths, "default")
    assert loaded.name == "default"
    assert loaded.description == "um perfil"
    assert loaded.host == "opencode"
    assert loaded.agents == {"builtin/orchestrator": True}
    assert loaded.skills == {"local/my-skill": True, "local/off": False}
    assert loaded.assignments == {"builtin/orchestrator": ["local/my-skill"]}
    assert loaded.policy == original.policy
    assert loaded.scope == "global"


def test_list_global_sorted_and_empty(paths: Paths) -> None:
    assert profiles.list_global(paths) == []

    profiles.save_global(paths, _profile(name="beta"))
    profiles.save_global(paths, _profile(name="alpha"))

    assert profiles.list_global(paths) == ["alpha", "beta"]


def test_load_global_not_found(paths: Paths) -> None:
    with pytest.raises(ProfileError) as caught:
        profiles.load_global(paths, "missing")
    assert caught.value.code == "profile_not_found"


def test_load_global_name_mismatch(paths: Paths) -> None:
    directory = profiles.profiles_dir(paths)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "other.yaml").write_text(
        "schema_version: 1\nprofile:\n  name: different\n", encoding="utf-8"
    )

    with pytest.raises(ProfileError) as caught:
        profiles.load_global(paths, "other")
    assert caught.value.code == "profile_name_mismatch"


def test_parse_profile_rejects_invalid_yaml() -> None:
    with pytest.raises(ProfileError) as caught:
        profiles.parse_profile("profile: [unclosed", scope="global")
    assert caught.value.code == "invalid_profile"


def test_parse_profile_rejects_unknown_key() -> None:
    with pytest.raises(ProfileError) as caught:
        profiles.parse_profile(
            "schema_version: 1\nprofile:\n  name: default\nsurprise: true\n",
            scope="global",
        )
    assert caught.value.code == "invalid_profile"


def test_project_profile_absent_returns_none(tmp_path: Path) -> None:
    assert profiles.load_project(tmp_path) is None


def test_project_profile_parses(tmp_path: Path) -> None:
    gaara = tmp_path / ".gaara"
    gaara.mkdir()
    (gaara / "profile.yaml").write_text(
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "agents:\n"
        "  local/my-agent: {enabled: true}\n",
        encoding="utf-8",
    )

    profile = profiles.load_project(tmp_path)
    assert profile is not None
    assert profile.scope == "project"
    assert profile.agents == {"local/my-agent": True}
    assert profile.path == gaara / "profile.yaml"


def test_project_profile_symlink_rejected(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    (real / "profile.yaml").write_text(
        "schema_version: 1\nprofile:\n  name: default\n", encoding="utf-8"
    )
    project = tmp_path / "project"
    project.mkdir()
    os.symlink(real, project / ".gaara")

    with pytest.raises(ProfileError) as caught:
        profiles.load_project(project)
    assert caught.value.code == "project_config_symlink"
