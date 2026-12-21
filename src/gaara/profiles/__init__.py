"""Profile CRUD and validation (docs/SPEC.md §8).

A profile is the user's desired state: toggles for agents/skills, per-agent skill
assignments and a monotonic security policy. Profiles live either globally
(``<config>/profiles/<name>.yaml``) or per project (``<root>/.gaara/profile.yaml``).

This module is pure I/O + validation. Trust is *not* enforced here: the resolver
decides whether a project's profile may be read (docs/SPEC.md §13).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import ValidationError

from gaara.fsutil import atomic_write_text, file_lock
from gaara.models import (
    SLUG_PATTERN,
    AssignmentEntry,
    ComponentToggle,
    Policy,
    ProfileMeta,
    ProfileModel,
)
from gaara.paths import Paths

PROFILE_SCHEMA_VERSION = 1
DEFAULT_PROFILE_NAME = "default"


class ProfileError(Exception):
    """Invalid or missing profile. ``code`` is stable for tests and exit codes."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(slots=True)
class Profile:
    """A parsed profile with toggles flattened for direct consumption."""

    name: str
    description: str | None
    host: str
    agents: dict[str, bool]
    skills: dict[str, bool]
    assignments: dict[str, list[str]]
    policy: Policy
    scope: str
    category: str | None = None
    models: dict[str, str] = field(default_factory=dict)
    path: Path | None = None


def profiles_dir(paths: Paths) -> Path:
    return paths.config / "profiles"


def global_profile_path(paths: Paths, name: str) -> Path:
    return profiles_dir(paths) / f"{name}.yaml"


def parse_profile(text: str, *, scope: str, path: Path | None = None) -> Profile:
    """Parse and validate a profile document. Raises ``ProfileError`` on any problem."""
    label = str(path) if path is not None else "<profile>"
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ProfileError("invalid_profile", f"{label}: {error}") from error
    if not isinstance(data, dict):
        raise ProfileError("invalid_profile", f"{label}: top-level YAML must be a mapping")
    try:
        model = ProfileModel.model_validate(data)
    except ValidationError as error:
        raise ProfileError("invalid_profile", f"{label}: {error}") from error

    return Profile(
        name=model.profile.name,
        description=model.profile.description,
        host=model.profile.host,
        agents={key: toggle.enabled for key, toggle in model.agents.items()},
        skills={key: toggle.enabled for key, toggle in model.skills.items()},
        assignments={key: list(entry.skills) for key, entry in model.assignments.items()},
        policy=model.policy,
        scope=scope,
        category=model.profile.category,
        models=dict(model.models),
        path=path,
    )


def load_global(paths: Paths, name: str) -> Profile:
    """Load a global profile by name. Missing/mismatch raise ``ProfileError``."""
    path = global_profile_path(paths, name)
    if not path.is_file() or path.is_symlink():
        raise ProfileError("profile_not_found", f"profile {name!r} not found at {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ProfileError("invalid_profile", f"{path}: {error}") from error

    profile = parse_profile(text, scope="global", path=path)
    if profile.name != path.stem:
        raise ProfileError(
            "profile_name_mismatch",
            f"profile name {profile.name!r} does not match file {path.stem!r}",
        )
    return profile


def list_global(paths: Paths) -> list[str]:
    """Sorted stems of global ``*.yaml`` profiles; empty when the dir is absent."""
    directory = profiles_dir(paths)
    if not directory.is_dir():
        return []
    return sorted(
        path.stem for path in directory.glob("*.yaml") if path.is_file() and not path.is_symlink()
    )


def load_project(project_root: Path) -> Profile | None:
    """Read ``<root>/.gaara/profile.yaml``. Returns ``None`` when absent.

    Does *not* enforce trust; the resolver gates on ``trust.is_trusted`` first.
    """
    root = Path(project_root).expanduser()
    gaara_dir = root / ".gaara"
    if gaara_dir.is_symlink():
        raise ProfileError("project_config_symlink", f"{gaara_dir} must be a real directory")
    if not gaara_dir.exists():
        return None
    if not gaara_dir.is_dir():
        raise ProfileError("invalid_project_config", f"{gaara_dir} is not a directory")

    profile_file = gaara_dir / "profile.yaml"
    if profile_file.is_symlink():
        raise ProfileError("project_config_symlink", f"{profile_file} must be a real file")
    if not profile_file.exists():
        return None
    if not profile_file.is_file():
        raise ProfileError("invalid_project_config", f"{profile_file} is not a file")

    try:
        text = profile_file.read_text(encoding="utf-8")
    except OSError as error:
        raise ProfileError("invalid_profile", f"{profile_file}: {error}") from error
    return parse_profile(text, scope="project", path=profile_file)


def default_profile() -> Profile:
    """Package defaults: no component enabled, the base policy, global scope."""
    return Profile(
        name=DEFAULT_PROFILE_NAME,
        description=None,
        host="opencode",
        agents={},
        skills={},
        assignments={},
        policy=Policy(),
        scope="global",
        path=None,
    )


def save_global(paths: Paths, profile: Profile) -> None:
    """Serialize ``profile`` to YAML atomically under the profile lock."""
    model = ProfileModel(
        schema_version=PROFILE_SCHEMA_VERSION,
        profile=ProfileMeta(
            name=profile.name,
            description=profile.description,
            category=profile.category,
            host=profile.host,
        ),
        policy=profile.policy,
        agents={
            key: ComponentToggle(enabled=value) for key, value in sorted(profile.agents.items())
        },
        skills={
            key: ComponentToggle(enabled=value) for key, value in sorted(profile.skills.items())
        },
        assignments={
            key: AssignmentEntry(skills=list(value))
            for key, value in sorted(profile.assignments.items())
        },
        models=dict(profile.models),
    )
    data = model.model_dump(mode="json")
    # Omit an unset category so existing profile files keep their shape.
    if data["profile"]["category"] is None:
        del data["profile"]["category"]
    text = yaml.safe_dump(data, sort_keys=True, allow_unicode=True)
    path = global_profile_path(paths, profile.name)
    with file_lock(paths.locks_dir / "profile.lock"):
        atomic_write_text(path, text)


def _validate_name(name: str) -> None:
    """Reject anything that is not a profile slug (reuses ``models.SLUG_PATTERN``)."""
    if not SLUG_PATTERN.fullmatch(name):
        raise ProfileError("invalid_profile_name", f"invalid profile name: {name!r}")


def _name_collides_case_insensitively(paths: Paths, name: str) -> bool:
    """True if an existing ``profiles_dir/*.yaml`` stem matches ``name`` ignoring case.

    Guards case-insensitive filesystems (NTFS, the macOS default): an externally placed
    ``Starter.yaml`` and a new ``starter`` are the same file there, which the exact-path
    check in :func:`create` misses on POSIX.
    """
    return any(stem.casefold() == name.casefold() for stem in list_global(paths))


def active_profile_path(paths: Paths) -> Path:
    """File holding the name of the active global profile (plain text)."""
    return paths.state / "active_profile"


def get_active(paths: Paths) -> str:
    """Return the active profile name, falling back to ``default`` when unset."""
    try:
        name = active_profile_path(paths).read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT_PROFILE_NAME
    return name or DEFAULT_PROFILE_NAME


def set_active(paths: Paths, name: str) -> None:
    """Persist the active profile name atomically under the profile lock."""
    _validate_name(name)
    with file_lock(paths.locks_dir / "profile.lock"):
        atomic_write_text(active_profile_path(paths), f"{name}\n")


def create(
    paths: Paths,
    name: str,
    *,
    host: str = "opencode",
    description: str | None = None,
) -> Profile:
    """Create a minimal global profile. Raises ``profile_exists`` if one is present."""
    _validate_name(name)
    if global_profile_path(paths, name).exists() or _name_collides_case_insensitively(paths, name):
        raise ProfileError("profile_exists", f"profile {name!r} already exists")
    profile = Profile(
        name=name,
        description=description,
        host=host,
        agents={},
        skills={},
        assignments={},
        policy=Policy(),
        scope="global",
    )
    save_global(paths, profile)
    return profile
