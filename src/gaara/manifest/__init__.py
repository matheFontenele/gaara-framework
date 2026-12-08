"""Manifest helpers needed by the 0C slice.

Full Pydantic models and `agent.yaml` validation land in Phase 1. What exists here is
the minimal, dependency-light parsing used for skill discovery.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_SLUG = 64
MAX_DESCRIPTION = 200


def is_valid_slug(value: str) -> bool:
    return bool(SLUG_RE.fullmatch(value)) and len(value) <= MAX_SLUG


def slugify(value: str) -> str:
    lowered = value.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:MAX_SLUG].strip("-")
    return slug or "skill"


def parse_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    """Return ``(frontmatter, body)``. Invalid frontmatter yields ``({}, text)``."""
    normalized = text.lstrip("\ufeff")
    if not normalized.startswith("---"):
        return {}, text
    end = normalized.find("\n---", 3)
    if end == -1:
        return {}, text
    raw = normalized[3:end].strip("\n")
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError:
        return {}, text
    if not isinstance(data, dict):
        return {}, text
    body = normalized[end + 4 :].lstrip("\n")
    return data, body


def infer_skill_meta(skill_dir: Path) -> dict[str, str | None]:
    """Infer name/description without ever modifying the source directory."""
    skill_file = skill_dir / "SKILL.md"
    if not skill_file.is_file():
        return {"name": skill_dir.name, "description": None}

    text = skill_file.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(text)

    name = meta.get("name")
    if not isinstance(name, str) or not name.strip():
        name = None
        for line in body.splitlines():
            if line.startswith("# "):
                name = line[2:].strip()
                break
    name = name or skill_dir.name

    description = meta.get("description")
    if not isinstance(description, str) or not description.strip():
        description = None
        seen_title = False
        for line in body.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            if stripped.startswith("# "):
                seen_title = True
                continue
            if seen_title or not stripped.startswith("#"):
                description = stripped
                break

    if description:
        description = " ".join(description.split())[:MAX_DESCRIPTION]
    return {"name": name, "description": description}
