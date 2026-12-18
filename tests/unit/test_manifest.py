"""Manifest loading and validation (docs/SPEC.md §2–§7)."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import make_symlink

from gaara.manifest import (
    ManifestError,
    load_agent,
    load_skill,
    slugify,
    validate_skill_frontmatter,
)
from gaara.models import Kind


def _write(directory: Path, name: str, text: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / name
    target.write_text(text, encoding="utf-8")
    return target


VALID_AGENT = """\
schema_version: 1
name: Meu Agente
description: Um agente de teste
prompt: PROMPT.md
tags: [coding, testing]
capabilities: [read, shell]
permissions:
  shell: ask
  network: deny
"""


def test_valid_agent_loads(tmp_path: Path) -> None:
    directory = tmp_path / "meu-agente"
    _write(directory, "agent.yaml", VALID_AGENT)
    _write(directory, "PROMPT.md", "# Prompt\n")

    meta = load_agent(directory)
    assert meta.kind is Kind.agent
    assert meta.slug == "meu-agente"
    assert meta.name == "Meu Agente"
    assert meta.entrypoint == "PROMPT.md"
    assert meta.tags == ("coding", "testing")
    assert meta.capabilities == ("read", "shell")
    assert meta.declared_permissions == {"shell": "ask", "network": "deny"}


def test_agent_category_parses(tmp_path: Path) -> None:
    directory = tmp_path / "meu-agente"
    _write(directory, "agent.yaml", VALID_AGENT + "category: engineering\n")
    _write(directory, "PROMPT.md", "# Prompt\n")

    meta = load_agent(directory)
    assert meta.category == "engineering"
    assert meta.manifest is not None
    assert meta.manifest.category == "engineering"


def test_agent_invalid_category_rejected(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", VALID_AGENT + "category: Not Valid\n")
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "invalid_manifest"


def test_agent_rejects_unknown_key(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", VALID_AGENT + "surprise: true\n")
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "invalid_manifest"
    assert "surprise" in str(caught.value)


def test_agent_requires_manifest(tmp_path: Path) -> None:
    directory = tmp_path / "só-prompt"
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "agent_manifest_required"


def test_agent_id_must_match_directory(tmp_path: Path) -> None:
    directory = tmp_path / "diretorio"
    _write(directory, "agent.yaml", "id: local/outro\n" + VALID_AGENT)
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "id_mismatch"


def test_agent_missing_prompt(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", VALID_AGENT)

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "missing_prompt"


def test_agent_prompt_cannot_escape(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", VALID_AGENT.replace("PROMPT.md", "../PROMPT.md"))
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "invalid_manifest"


def test_agent_symlinked_prompt_is_rejected(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", VALID_AGENT)
    real = _write(tmp_path, "real.md", "# Prompt\n")
    make_symlink(directory / "PROMPT.md", real)

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "missing_prompt"


def test_invalid_id_pattern(tmp_path: Path) -> None:
    directory = tmp_path / "agente"
    _write(directory, "agent.yaml", "id: Local/Mau_ID\n" + VALID_AGENT)
    _write(directory, "PROMPT.md", "# Prompt\n")

    with pytest.raises(ManifestError) as caught:
        load_agent(directory)
    assert caught.value.code == "invalid_manifest"


def test_skill_with_manifest(tmp_path: Path) -> None:
    directory = tmp_path / "minha-skill"
    _write(
        directory,
        "skill.yaml",
        "name: Minha Skill\ndescription: Faz coisas\nentrypoint: SKILL.md\ntags: [coding]\n",
    )
    _write(directory, "SKILL.md", "# Minha Skill\n")

    meta = load_skill(directory)
    assert meta.kind is Kind.skill
    assert meta.slug == "minha-skill"
    assert meta.entrypoint == "SKILL.md"
    assert meta.tags == ("coding",)


def test_drop_in_skill_is_inferred(tmp_path: Path) -> None:
    directory = tmp_path / "drop-in"
    _write(directory, "SKILL.md", "# Título Inferido\n\nDescrição inferida.\n")

    meta = load_skill(directory)
    assert meta.slug == "drop-in"
    assert meta.name == "Título Inferido"
    assert meta.manifest is None


def test_skill_missing_entrypoint(tmp_path: Path) -> None:
    directory = tmp_path / "vazia"
    directory.mkdir()

    with pytest.raises(ManifestError) as caught:
        load_skill(directory)
    assert caught.value.code == "skill_entrypoint_missing"


def test_skill_id_must_match_directory(tmp_path: Path) -> None:
    directory = tmp_path / "uma-skill"
    _write(directory, "skill.yaml", "id: local/outra\nname: X\ndescription: Y\n")
    _write(directory, "SKILL.md", "# X\n")

    with pytest.raises(ManifestError) as caught:
        load_skill(directory)
    assert caught.value.code == "id_mismatch"


def test_slugify_strips_diacritics() -> None:
    assert slugify("com espaço e acento") == "com-espaco-e-acento"


def test_slugify_ascii_unchanged() -> None:
    assert slugify("my-skill") == "my-skill"
    assert slugify("My Skill") == "my-skill"


def test_validate_skill_frontmatter_accepts_well_formed(tmp_path: Path) -> None:
    directory = tmp_path / "minha-skill"
    _write(
        directory,
        "SKILL.md",
        "---\nname: minha-skill\ndescription: Faz coisas\n---\n\n# Minha\n",
    )
    assert validate_skill_frontmatter(directory) == []


def test_validate_skill_frontmatter_flags_invalid_yaml(tmp_path: Path) -> None:
    directory = tmp_path / "quebrado"
    _write(directory, "SKILL.md", "---\nname: [quebrado\n---\n\n# X\n")
    problems = validate_skill_frontmatter(directory)
    assert any("YAML" in problem for problem in problems)


def test_validate_skill_frontmatter_flags_missing_frontmatter(tmp_path: Path) -> None:
    directory = tmp_path / "sem-fm"
    _write(directory, "SKILL.md", "# Título\n")
    problems = validate_skill_frontmatter(directory)
    assert any("sem frontmatter" in problem for problem in problems)


def test_validate_skill_frontmatter_flags_name_dir_mismatch(tmp_path: Path) -> None:
    directory = tmp_path / "nome-diferente"
    _write(
        directory,
        "SKILL.md",
        "---\nname: outro-nome\ndescription: ok\n---\n\n# X\n",
    )
    problems = validate_skill_frontmatter(directory)
    assert any("slug do diretório" in problem for problem in problems)


def test_validate_skill_frontmatter_flags_missing_name_and_description(tmp_path: Path) -> None:
    directory = tmp_path / "só-nome"
    _write(directory, "SKILL.md", "---\nname: só-nome\n---\n\n# X\n")
    problems = validate_skill_frontmatter(directory)
    assert any("description" in problem for problem in problems)
