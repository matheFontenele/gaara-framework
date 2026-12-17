"""`skill add`/`skill enable` validate the SKILL.md frontmatter the host receives.

The host is handed SKILL.md verbatim and authorizes a skill by its DIRECTORY slug,
so the frontmatter must be valid YAML with a ``description`` and a ``name`` equal to
that slug. Without ``--apply`` the problems are a WARNING (exit 0); with ``--apply``
they abort as a usage error (EXIT_USAGE). A well-formed (Superpowers-style) skill
passes untouched.
"""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

INVALID_YAML = "---\nname: [quebrado\n---\n\n# X\n"
NO_FRONTMATTER = "# Título\n"
NAME_MISMATCH = "---\nname: outro-nome\ndescription: ok\n---\n\n# X\n"
WELL_FORMED = "---\nname: minha-skill\ndescription: Faz coisas\n---\n\n# Minha\n"

BAD_CASES = {
    "quebrado": INVALID_YAML,
    "sem-frontmatter": NO_FRONTMATTER,
    "nome-diferente": NAME_MISMATCH,
}


def _skill(tmp_path: Path, name: str, text: str) -> Path:
    directory = tmp_path / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(text, encoding="utf-8")
    return directory


def test_skill_add_warns_on_bad_frontmatter(paths: Paths, tmp_path: Path) -> None:
    for name, text in BAD_CASES.items():
        directory = _skill(tmp_path, name, text)
        result = runner.invoke(app, ["skill", "add", str(directory)])
        assert result.exit_code == 0, result.stdout
        assert "frontmatter do SKILL.md" in result.stdout, result.stdout


def test_skill_add_apply_blocks_bad_frontmatter(paths: Paths, tmp_path: Path) -> None:
    for name, text in BAD_CASES.items():
        directory = _skill(tmp_path, name, text)
        result = runner.invoke(app, ["skill", "add", str(directory), "--apply", "--yes"])
        assert result.exit_code == 1, result.stdout
        assert "corrija" in result.stdout, result.stdout


def test_skill_add_accepts_well_formed_frontmatter(paths: Paths, tmp_path: Path) -> None:
    directory = _skill(tmp_path, "minha-skill", WELL_FORMED)
    result = runner.invoke(app, ["skill", "add", str(directory)])
    assert result.exit_code == 0, result.stdout
    assert "aviso" not in result.stdout


def test_skill_add_accepts_superpowers_style_multi_file(paths: Paths, tmp_path: Path) -> None:
    directory = tmp_path / "brainstorming"
    (directory / "references").mkdir(parents=True)
    (directory / "references" / "method.md").write_text("# Method\n", encoding="utf-8")
    (directory / "SKILL.md").write_text(
        "---\n"
        "name: brainstorming\n"
        "description: Explore options before committing to one.\n"
        "---\n\n"
        "# Brainstorming\n\nSee `references/method.md`.\n",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["skill", "add", str(directory)])
    assert result.exit_code == 0, result.stdout
    assert "aviso" not in result.stdout


def test_skill_enable_warns_but_does_not_block(paths: Paths, tmp_path: Path) -> None:
    directory = _skill(tmp_path, "sem-frontmatter", NO_FRONTMATTER)
    assert runner.invoke(app, ["skill", "add", str(directory)]).exit_code == 0

    enabled = runner.invoke(app, ["skill", "enable", "local/sem-frontmatter", "--yes"])
    assert enabled.exit_code == 0, enabled.stdout
    assert "frontmatter do SKILL.md" in enabled.stdout


def test_skill_enable_builtin_display_name_no_warning(paths: Paths, monkeypatch) -> None:
    packages = Path(__file__).resolve().parents[2] / "packages"
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(packages))
    enabled = runner.invoke(app, ["skill", "enable", "builtin/g-security", "--yes"])
    assert enabled.exit_code == 0, enabled.stdout
    assert "frontmatter do SKILL.md" not in enabled.stdout
