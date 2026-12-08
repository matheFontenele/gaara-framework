"""Pydantic models for manifests and shared enums (docs/SPEC.md §2–§7).

Validation is strict on purpose: unknown keys are rejected so a typo cannot silently
disable a declared constraint.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ID_PATTERN = re.compile(r"^(builtin|local)/[a-z0-9]+(-[a-z0-9]+)*$")
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
HOST_SLUG_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")

OFFICIAL_TAGS = frozenset(
    {
        "orchestration",
        "research",
        "codebase",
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

    @field_validator("prompt")
    @classmethod
    def _validate_prompt(cls, value: str) -> str:
        return _check_relative_path(value, "prompt")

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
