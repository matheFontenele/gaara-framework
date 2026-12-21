"""Pydantic models for manifests and shared enums (docs/SPEC.md §2–§7).

Validation is strict on purpose: unknown keys are rejected so a typo cannot silently
disable a declared constraint.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

ID_PATTERN = re.compile(r"^(builtin|local)/[a-z0-9]+(-[a-z0-9]+)*$")
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
HOST_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
MODEL_PATTERN = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._@:+-]+$")

OFFICIAL_TAGS = frozenset(
    {
        "orchestration",
        "research",
        "codebase",
        "web",
        "implementation",
        "coding",
        "security",
        "appsec",
        "threat-modeling",
        "testing",
        "verification",
        "quality",
        "ui-ux",
        "accessibility",
        "design-system",
        "git",
        "version-control",
        "documentation",
        "automation",
        "devops",
        "frontend",
        "backend",
        "api",
        "database",
        "data-engineering",
    }
)

PERMISSION_ACTIONS = frozenset({"read", "write", "shell", "network", "mcp", "subagent"})

# Policy ceilings (docs/SPEC.md §4.2). The defaults *are* the hard ceilings: nobody —
# not the global profile, not a project, not the CLI — can raise a limit above them.
MAX_FILES_CEIL = 500
MAX_TOTAL_BYTES_CEIL = 26_214_400
MAX_FILE_BYTES_CEIL = 5_242_880
MAX_DEPTH_CEIL = 12

_LIMIT_CEILINGS = {
    "max_files": MAX_FILES_CEIL,
    "max_total_bytes": MAX_TOTAL_BYTES_CEIL,
    "max_file_bytes": MAX_FILE_BYTES_CEIL,
    "max_depth": MAX_DEPTH_CEIL,
}


class Capability(StrEnum):
    read = "read"
    write = "write"
    shell = "shell"
    network = "network"
    mcp = "mcp"
    subagent = "subagent"


class Effect(StrEnum):
    allow = "allow"
    ask = "ask"
    deny = "deny"


class Provenance(StrEnum):
    user_authored = "user_authored"
    unknown = "unknown"
    git_checkout = "git_checkout"


class Kind(StrEnum):
    agent = "agent"
    skill = "skill"


class Scope(StrEnum):
    global_ = "global"
    project = "project"


def _check_relative_path(value: str, field: str) -> str:
    candidate = value.strip()
    if not candidate:
        msg = f"{field} must not be empty"
        raise ValueError(msg)
    if candidate.startswith("/") or candidate.startswith("\\"):
        msg = f"{field} must be relative, got {candidate!r}"
        raise ValueError(msg)
    parts = candidate.replace("\\", "/").split("/")
    if ".." in parts:
        msg = f"{field} must not escape the component: {candidate!r}"
        raise ValueError(msg)
    return "/".join(part for part in parts if part not in {"", "."})


def _check_tag_list(tags: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for tag in tags:
        cleaned = tag.strip()
        if not cleaned:
            msg = "empty tag"
            raise ValueError(msg)
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class Compatibility(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    hosts: list[str] = Field(default_factory=lambda: ["opencode"])

    @field_validator("hosts")
    @classmethod
    def _validate_hosts(cls, value: list[str]) -> list[str]:
        if not value:
            msg = "compatibility.hosts must not be empty"
            raise ValueError(msg)
        for host in value:
            if not HOST_SLUG_PATTERN.fullmatch(host):
                msg = f"invalid host name: {host!r}"
                raise ValueError(msg)
        return value


class Community(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    discussion_url: str | None = None


class Routing(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    delegates_to: list[str] = Field(default_factory=list)

    @field_validator("delegates_to")
    @classmethod
    def _validate_ids(cls, value: list[str]) -> list[str]:
        for item in value:
            if not ID_PATTERN.fullmatch(item):
                msg = f"invalid component id in routing: {item!r}"
                raise ValueError(msg)
        return value


class AgentManifest(BaseModel):
    """`agent.yaml` (docs/SPEC.md §6.1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    id: str | None = None
    name: str = Field(min_length=1, max_length=80)
    version: str | None = None
    description: str = Field(min_length=1, max_length=500)
    category: str | None = None
    mode: Literal["primary", "subagent", "all"] | None = None
    model: str | None = None
    prompt: str = "PROMPT.md"
    author: str | None = None
    license: str | None = None
    tags: list[str] = Field(default_factory=list)
    accepted_skill_tags: list[str] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    capabilities: list[Capability] = Field(default_factory=list)
    permissions: dict[str, Effect] = Field(default_factory=dict)
    required_skills: list[str] = Field(default_factory=list)
    recommended_skills: list[str] = Field(default_factory=list)
    routing: Routing | None = None
    compatibility: Compatibility = Field(default_factory=Compatibility)
    community: Community = Field(default_factory=Community)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str | None) -> str | None:
        if value is not None and not ID_PATTERN.fullmatch(value):
            msg = f"invalid component id: {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str | None) -> str | None:
        if value is not None and not SLUG_PATTERN.fullmatch(value):
            msg = f"invalid category: {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("prompt")
    @classmethod
    def _validate_prompt(cls, value: str) -> str:
        return _check_relative_path(value, "prompt")

    @field_validator("model")
    @classmethod
    def _validate_model(cls, value: str | None) -> str | None:
        if value is not None and not MODEL_PATTERN.fullmatch(value):
            msg = f"invalid model (expected provider/model): {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("tags", "accepted_skill_tags")
    @classmethod
    def _validate_tags(cls, value: list[str]) -> list[str]:
        return _check_tag_list(value)

    @field_validator("permissions")
    @classmethod
    def _validate_permissions(cls, value: dict[str, Effect]) -> dict[str, Effect]:
        unknown = sorted(set(value) - PERMISSION_ACTIONS)
        if unknown:
            msg = f"unknown permission actions: {unknown}"
            raise ValueError(msg)
        return value

    @field_validator("required_skills", "recommended_skills")
    @classmethod
    def _validate_skill_ids(cls, value: list[str]) -> list[str]:
        for item in value:
            if not ID_PATTERN.fullmatch(item):
                msg = f"invalid skill id: {item!r}"
                raise ValueError(msg)
        return value


class SkillManifest(BaseModel):
    """`skill.yaml` (docs/SPEC.md §6.2). Optional for drop-in skills."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    id: str | None = None
    name: str = Field(min_length=1, max_length=80)
    version: str | None = None
    description: str = Field(min_length=1, max_length=500)
    entrypoint: str = "SKILL.md"
    tags: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    scripts: list[str] = Field(default_factory=list)
    permissions: dict[str, Effect] = Field(default_factory=dict)
    compatibility: Compatibility = Field(default_factory=Compatibility)
    author: str | None = None
    license: str | None = None
    community: Community = Field(default_factory=Community)

    @field_validator("id")
    @classmethod
    def _validate_id(cls, value: str | None) -> str | None:
        if value is not None and not ID_PATTERN.fullmatch(value):
            msg = f"invalid component id: {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("entrypoint")
    @classmethod
    def _validate_entrypoint(cls, value: str) -> str:
        return _check_relative_path(value, "entrypoint")

    @field_validator("files", "scripts")
    @classmethod
    def _validate_files(cls, value: list[str]) -> list[str]:
        return [_check_relative_path(item, "file") for item in value]

    @field_validator("tags")
    @classmethod
    def _validate_tags(cls, value: list[str]) -> list[str]:
        return _check_tag_list(value)

    @field_validator("permissions")
    @classmethod
    def _validate_permissions(cls, value: dict[str, Effect]) -> dict[str, Effect]:
        unknown = sorted(set(value) - PERMISSION_ACTIONS)
        if unknown:
            msg = f"unknown permission actions: {unknown}"
            raise ValueError(msg)
        return value


def is_official_tag(tag: str) -> bool:
    return tag in OFFICIAL_TAGS


class PolicyLimits(BaseModel):
    """Snapshot limits, fail-closed above the hard ceilings (docs/SPEC.md §4.2)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    max_files: int = MAX_FILES_CEIL
    max_total_bytes: int = MAX_TOTAL_BYTES_CEIL
    max_file_bytes: int = MAX_FILE_BYTES_CEIL
    max_depth: int = MAX_DEPTH_CEIL

    @field_validator("max_files", "max_total_bytes", "max_file_bytes", "max_depth")
    @classmethod
    def _validate_limit(cls, value: int, info: ValidationInfo) -> int:
        ceiling = _LIMIT_CEILINGS[info.field_name]
        if value < 1 or value > ceiling:
            msg = f"{info.field_name} must be between 1 and {ceiling}, got {value}"
            raise ValueError(msg)
        return value


class Policy(BaseModel):
    """Effective security policy. Monotonic: layers can only harden it (SPEC §8.3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    strict: bool = False
    scanner_enabled: bool = True
    limits: PolicyLimits = Field(default_factory=PolicyLimits)

    @classmethod
    def merge(cls, base: Policy, override: Policy) -> tuple[Policy, list[str]]:
        """Return ``(most_restrictive, relaxations)``.

        ``relaxations`` holds one human-readable message per override attempt that tried
        to loosen a value (disable ``strict``/scanner or raise a limit); the more
        restrictive ``base`` value is always kept. Empty when the override only tightens.
        """
        relaxations: list[str] = []
        if base.strict and not override.strict:
            relaxations.append("strict cannot be disabled; keeping strict=true")
        if base.scanner_enabled and not override.scanner_enabled:
            relaxations.append("scanner cannot be disabled; keeping scanner_enabled=true")

        effective: dict[str, int] = {}
        for name in _LIMIT_CEILINGS:
            current = getattr(base.limits, name)
            proposed = getattr(override.limits, name)
            if proposed > current:
                relaxations.append(f"{name} cannot be raised above {current}; keeping {current}")
                effective[name] = current
            else:
                effective[name] = proposed

        merged = cls(
            strict=base.strict or override.strict,
            # True (scanner on) is the restrictive value, so keep it if any layer enables it.
            scanner_enabled=base.scanner_enabled or override.scanner_enabled,
            limits=PolicyLimits(**effective),
        )
        return merged, relaxations


class ProfileMeta(BaseModel):
    """Identity block of a profile (docs/SPEC.md §8.1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    description: str | None = None
    # Presentation group shown by ``gaara team list/show`` (docs/SPEC.md §7).
    category: str | None = None
    host: str = "opencode"

    @field_validator("name")
    @classmethod
    def _validate_name(cls, value: str) -> str:
        if not SLUG_PATTERN.fullmatch(value):
            msg = f"invalid profile name: {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("category")
    @classmethod
    def _validate_category(cls, value: str | None) -> str | None:
        if value is not None and not SLUG_PATTERN.fullmatch(value):
            msg = f"invalid category: {value!r}"
            raise ValueError(msg)
        return value

    @field_validator("host")
    @classmethod
    def _validate_host(cls, value: str) -> str:
        if not HOST_SLUG_PATTERN.fullmatch(value):
            msg = f"invalid host: {value!r}"
            raise ValueError(msg)
        return value


class ComponentToggle(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = True


class AssignmentEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    skills: list[str] = Field(default_factory=list)

    @field_validator("skills")
    @classmethod
    def _validate_skills(cls, value: list[str]) -> list[str]:
        for item in value:
            if not ID_PATTERN.fullmatch(item):
                msg = f"invalid skill id: {item!r}"
                raise ValueError(msg)
        return value


class ProfileModel(BaseModel):
    """On-disk profile document (docs/SPEC.md §8.1)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = 1
    profile: ProfileMeta
    policy: Policy = Field(default_factory=Policy)
    agents: dict[str, ComponentToggle] = Field(default_factory=dict)
    skills: dict[str, ComponentToggle] = Field(default_factory=dict)
    assignments: dict[str, AssignmentEntry] = Field(default_factory=dict)
    # Per-agent model overrides, ``{component_id: "provider/model"}``. Applied on top
    # of ``agent.yaml.model`` at install time, so changing a model needs only
    # ``gaara install`` — never a re-snapshot or a digest change (docs/SPEC.md §8.1).
    models: dict[str, str] = Field(default_factory=dict)

    @field_validator("agents", "skills", "assignments")
    @classmethod
    def _validate_keys(cls, value: dict[str, object]) -> dict[str, object]:
        for key in value:
            if not ID_PATTERN.fullmatch(key):
                msg = f"invalid component id: {key!r}"
                raise ValueError(msg)
        return value

    @field_validator("models")
    @classmethod
    def _validate_models(cls, value: dict[str, str]) -> dict[str, str]:
        for component_id, model in value.items():
            if not ID_PATTERN.fullmatch(component_id):
                msg = f"invalid component id in models: {component_id!r}"
                raise ValueError(msg)
            if not MODEL_PATTERN.fullmatch(model):
                msg = f"invalid model (expected provider/model): {model!r}"
                raise ValueError(msg)
        return value
