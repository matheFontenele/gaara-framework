"""Doctor/refresh compare profile *content*, not YAML serialization (v0.2.0 regression).

Writing a profile through ``profiles.save_global`` re-emits it with an explicit
``policy:``/``models: {}`` block, so a semantically identical profile used to diverge
from the shipped ``basic-team.yaml`` on raw text and pin ``gaara doctor`` at 95/100.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaara import profiles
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


def _doctor() -> str:
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    return result.stdout


def test_round_trip_save_keeps_doctor_green(initial) -> None:
    profiles.save_global(initial, profiles.load_global(initial, "basic-team"))

    out = _doctor()
    assert DIVERGENCE not in out, out
    assert "saúde: 100/100" in out, out


def test_toggle_agent_off_then_on_keeps_doctor_green(initial) -> None:
    assert runner.invoke(app, ["agent", "disable", "builtin/explorer"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", "builtin/explorer", "--yes"]).exit_code == 0

    out = _doctor()
    assert DIVERGENCE not in out, out
    assert "saúde: 100/100" in out, out


def test_add_then_remove_skill_keeps_doctor_green(initial) -> None:
    assert runner.invoke(app, ["skill", "disable", "builtin/g-security"]).exit_code == 0
    assert runner.invoke(app, ["skill", "enable", "builtin/g-security", "--yes"]).exit_code == 0

    out = _doctor()
    assert DIVERGENCE not in out, out
    assert "saúde: 100/100" in out, out


def test_real_divergence_still_detected(initial) -> None:
    assert runner.invoke(app, ["agent", "disable", "builtin/explorer"]).exit_code == 0

    out = _doctor()
    assert DIVERGENCE in out, out
    assert "saúde: 100/100" not in out, out


def test_corrupt_global_profile_flagged_without_crashing(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init"]).exit_code == 0  # active profile = default
    (paths.config / "profiles" / "basic-team.yaml").write_text(
        "agents: [unclosed\n", encoding="utf-8"
    )

    out = _doctor()
    assert DIVERGENCE in out, out


def test_refresh_reports_up_to_date_for_semantic_match(initial) -> None:
    profiles.save_global(initial, profiles.load_global(initial, "basic-team"))

    result = runner.invoke(app, ["profile", "refresh", "basic-team"])
    assert result.exit_code == 0, result.stdout
    assert "already up to date" in result.stdout, result.stdout
    assert not list((initial.config / "profiles").glob("basic-team.yaml.*.bak"))
