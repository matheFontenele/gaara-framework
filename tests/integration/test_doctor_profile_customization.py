"""Doctor tells an intentional profile customization apart from a stale shipped pack (#2).

After ``init --starter`` provisions ``basic-team``, its shipped pack digest is recorded
in GAARA state. Adding an external skill or removing a shipped skill/assignment is normal
use: the profile diverges semantically but the pack is unchanged, so ``doctor`` stays at
100/100 with an informational line. When the shipped pack itself moves on (digest changed)
or a shipped agent default is removed, the divergence is still flagged with the refresh
suggestion.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaara.cli import app

runner = CliRunner()
PACKAGES = Path(__file__).resolve().parents[2] / "packages"
DIVERGENCE = "content differs from the shipped pack"


@pytest.fixture
def initial(paths, monkeypatch):
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    result = runner.invoke(app, ["init", "--starter"])
    assert result.exit_code == 0, result.stdout
    return paths


def _valid_skill(tmp_path: Path, name: str) -> Path:
    directory = tmp_path / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: skill de teste\n---\n\n# {name}\n",
        encoding="utf-8",
    )
    return directory


def _doctor() -> str:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    return result.stdout


def test_added_skill_is_informational_not_a_problem(initial, tmp_path) -> None:
    skill = _valid_skill(tmp_path, "minha-skill")
    add = runner.invoke(app, ["skill", "add", str(skill), "-a", "debugger", "--apply", "--yes"])
    assert add.exit_code == 0, add.stdout

    out = _doctor()
    assert "saúde: 100/100" in out, out
    assert DIVERGENCE not in out, out
    assert "basic-team: perfil customizado (sem problema)" in out, out


def test_removing_builtin_skill_from_agent_is_customization(initial) -> None:
    removed = runner.invoke(
        app, ["agent", "skills", "remove", "builtin/explorer", "builtin/g-explorer", "--apply"]
    )
    assert removed.exit_code == 0, removed.stdout

    out = _doctor()
    assert "saúde: 100/100" in out, out
    assert DIVERGENCE not in out, out
    assert "profile refresh" not in out, out


def test_changed_shipped_pack_still_flags_update(initial, tmp_path, monkeypatch) -> None:
    # Point at a temp copy of the pack whose basic-team profile has moved on.
    copy = tmp_path / "pack"
    shutil.copytree(PACKAGES, copy)
    shipped = copy / "profiles" / "basic-team.yaml"
    text = shipped.read_text(encoding="utf-8").replace(
        "  builtin/explorer:\n    enabled: true\n",
        "  builtin/explorer:\n    enabled: false\n",
    )
    shipped.write_text(text, encoding="utf-8")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(copy))

    out = _doctor()
    assert DIVERGENCE in out, out
    assert "saúde: 100/100" not in out, out
