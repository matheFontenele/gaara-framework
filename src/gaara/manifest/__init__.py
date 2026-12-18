"""Manifest parsing and validation (docs/SPEC.md §6).

`load_agent` requires `agent.yaml`; `load_skill` accepts a drop-in `SKILL.md` and infers
name/description when `skill.yaml` is absent. Errors carry a stable ``code`` so the CLI
can map them to exit codes and tests can assert on them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from gaara.models import AgentManifest, Kind, SkillManifest

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
MAX_SLUG = 64
MAX_DESCRIPTION = 200


def is_valid_slug(value: str) -> bool:
    return bool(SLUG_RE.fullmatch(value)) and len(value) <= MAX_SLUG


def slugify(value: str) -> str:
    # Fold accents to ASCII (NFKD + drop combining marks) before the ASCII regex,
    # so a directory like "com espaço e acento" becomes "com-espaco-e-acento".
    lowered = unicodedata.normalize("NFKD", value.strip().lower())
    lowered = "".join(ch for ch in lowered if not unicodedata.combining(ch))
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


def validate_skill_frontmatter(skill_dir: Path, *, check_name: bool = True) -> list[str]:
    """Human-readable problems with a skill's ``SKILL.md`` frontmatter, or ``[]``.

    The host is handed the file verbatim and authorizes the skill by its DIRECTORY
    slug (the id ``resource`` comes from the path), so GAARA requires a valid YAML
    frontmatter carrying ``name`` (equal to the directory slug) and ``description``.
    ``check_name=False`` skips the slug comparison for shipped builtins, whose
    display ``name`` is not the authorizing id (docs/OPENCODE_SPIKE.md §3.1).
    Reads only — the source directory is never modified. An absent ``SKILL.md`` is
    left to ``load_skill`` (``skill_entrypoint_missing``).
    """
    skill_file = skill_dir / "SKILL.md"
    if skill_file.is_symlink() or not skill_file.is_file():
        return []

    text = skill_file.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
    if not text.startswith("---"):
        return ["SKILL.md sem frontmatter (bloco --- … --- ausente)"]
    end = text.find("\n---", 3)
    if end == -1:
        return ["SKILL.md com frontmatter aberto e não fechado (--- … ---)"]
    try:
        data = yaml.safe_load(text[3:end].strip("\n"))
    except yaml.YAMLError as error:
        return [f"frontmatter YAML inválido: {' '.join(str(error).split())}"]
    if not isinstance(data, dict):
        return ["frontmatter deve ser um mapeamento YAML"]

    problems: list[str] = []
    slug = slugify(skill_dir.name)
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        problems.append("frontmatter sem `name`")
    elif check_name and name.strip() != slug:
        problems.append(
            f"`name` {name.strip()!r} != slug do diretório {slug!r} "
            "(o host autoriza pelo nome do diretório)"
        )
    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        problems.append("frontmatter sem `description`")
    return problems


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


class ManifestError(Exception):
    """Invalid or incomplete component. ``code`` is stable for tests and exit codes."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class ComponentMeta:
    kind: Kind
    slug: str
    name: str
    description: str | None
    entrypoint: str
    manifest: AgentManifest | SkillManifest | None
    tags: tuple[str, ...] = ()
    capabilities: tuple[str, ...] = ()
    category: str | None = None

    @property
    def declared_permissions(self) -> dict[str, str]:
        if self.manifest is None:
            return {}
        return {key: value.value for key, value in self.manifest.permissions.items()}


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ManifestError("unreadable_manifest", f"{path}: {error}") from error
    if not isinstance(data, dict):
        raise ManifestError("invalid_manifest", f"{path}: top-level YAML must be a mapping")
    return data


def _format_validation_error(error: ValidationError) -> str:
    """Short per-field lines for a manifest ``ValidationError`` (no pydantic dump)."""
    lines: list[str] = []
    for item in error.errors():
        field = ".".join(str(part) for part in item["loc"]) or "(root)"
        if field == "id":
            lines.append(
                "id: inválido. Esperado: namespace/nome (ex.: local/meu-revisor), "
                "igual ao nome do diretório"
            )
        elif field == "name":
            lines.append("name: obrigatório")
        else:
            lines.append(f"{field}: {item['msg']}")
    return "\n".join(lines)


def _validate_inside(base: Path, relative: str, code: str) -> Path:
    target = (base / relative).resolve()
    try:
        target.relative_to(base.resolve())
    except ValueError as error:
        raise ManifestError(code, f"{relative!r} escapes the component directory") from error
    if target.is_symlink() or not target.is_file():
        raise ManifestError(code, f"missing or symlinked file: {relative}")
    return target


def _check_slug(manifest_id: str | None, directory: Path, kind: Kind) -> str:
    directory_slug = slugify(directory.name)
    if manifest_id is None:
        return directory_slug
    slug = manifest_id.split("/", 1)[1]
    if slug != directory_slug:
        raise ManifestError(
            "id_mismatch",
            f"manifest id {manifest_id!r} does not match directory {directory.name!r}",
        )
    return slug


def load_agent(directory: Path, *, slug: str | None = None) -> ComponentMeta:
    """Load and validate an agent directory. `agent.yaml` is mandatory.

    ``slug`` lets a caller load a relocated copy (e.g. a store snapshot whose
    directory name is the content hash) and skip the directory-name check.
    """
    manifest_path = directory / "agent.yaml"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise ManifestError("agent_manifest_required", f"agent.yaml missing in {directory}")
    try:
        manifest = AgentManifest.model_validate(_read_yaml(manifest_path))
    except ValidationError as error:
        raise ManifestError("invalid_manifest", _format_validation_error(error)) from error
    _validate_inside(directory, manifest.prompt, "missing_prompt")
    if slug is None:
        slug = _check_slug(manifest.id, directory, Kind.agent)
    return ComponentMeta(
        kind=Kind.agent,
        slug=slug,
        name=manifest.name,
        description=manifest.description,
        entrypoint=manifest.prompt,
        manifest=manifest,
        tags=tuple(manifest.tags),
        capabilities=tuple(capability.value for capability in manifest.capabilities),
        category=manifest.category,
    )


def load_skill(directory: Path, *, slug: str | None = None) -> ComponentMeta:
    """Load a skill directory. `skill.yaml` is optional; `SKILL.md` is required.

    ``slug`` lets a caller load a relocated copy (e.g. a store snapshot whose
    directory name is the content hash) and skip the directory-name check.
    """
    skill_file = directory / "SKILL.md"
    if skill_file.is_symlink() or not skill_file.is_file():
        raise ManifestError("skill_entrypoint_missing", f"SKILL.md missing in {directory}")

    manifest_path = directory / "skill.yaml"
    if manifest_path.is_file() and not manifest_path.is_symlink():
        try:
            manifest = SkillManifest.model_validate(_read_yaml(manifest_path))
        except ValidationError as error:
            raise ManifestError("invalid_manifest", _format_validation_error(error)) from error
        _validate_inside(directory, manifest.entrypoint, "missing_entrypoint")
        resolved_slug = (
            slug if slug is not None else _check_slug(manifest.id, directory, Kind.skill)
        )
        return ComponentMeta(
            kind=Kind.skill,
            slug=resolved_slug,
            name=manifest.name,
            description=manifest.description,
            entrypoint=manifest.entrypoint,
            manifest=manifest,
            tags=tuple(manifest.tags),
        )

    inferred = infer_skill_meta(directory)
    return ComponentMeta(
        kind=Kind.skill,
        slug=slug if slug is not None else slugify(directory.name),
        name=str(inferred["name"]),
        description=inferred["description"],
        entrypoint="SKILL.md",
        manifest=None,
    )
