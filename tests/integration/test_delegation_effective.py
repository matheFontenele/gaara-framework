"""Effective delegation scope: orchestrator only delegates to the materialized team.

Plan §8 / Fase 5. The host enforces ``routing.delegates_to`` ∩ enabled profile ∩
agents materialized in the same install via ``subagent`` permission rules: wildcard
``deny`` followed by one ``allow`` per effective host id (last matching rule wins).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import opencode_config_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
runner = CliRunner()

# ``basic-team`` (what ``init --starter`` activates): the only delegates enabled.
TEAM_DELEGATES = ("explorer", "implementer", "security", "tester")
CATALOG_DELEGATES = (
    "researcher",
    "reviewer",
    "designer",
    "debugger",
    "docs-writer",
    "architect",
    "git-manager",
)
OTHER_AGENTS = TEAM_DELEGATES


def _rules(agent_slug: str) -> list[dict[str, str]]:
    path = opencode_config_dir() / "agents" / f"gaara-{agent_slug}.md"
    assert path.is_file(), f"missing generated agent: {path}"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path}: frontmatter must open the file"
    _, _, rest = text.partition("---\n")
    frontmatter, _, _ = rest.partition("\n---")
    data = yaml.safe_load(frontmatter)
    assert isinstance(data, dict) and "permissions" in data, f"{path}: no permissions block"
    return data["permissions"]


def _subagent_rules(agent_slug: str) -> list[dict[str, str]]:
    return [rule for rule in _rules(agent_slug) if rule["action"] == "subagent"]


def _subagent_allows(agent_slug: str) -> list[str]:
    return [rule["resource"] for rule in _subagent_rules(agent_slug) if rule["effect"] == "allow"]


def _assert_deny_before_allows(rules: list[dict[str, str]]) -> None:
    deny_indexes = [
        index
        for index, rule in enumerate(rules)
        if rule["action"] == "subagent" and rule["resource"] == "*" and rule["effect"] == "deny"
    ]
    assert deny_indexes, "missing subagent wildcard deny"
    allow_indexes = [
        index
        for index, rule in enumerate(rules)
        if rule["action"] == "subagent" and rule["effect"] == "allow"
    ]
    assert all(index > deny_indexes[0] for index in allow_indexes), rules


def _init_team(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    initialized = runner.invoke(app, ["init", "--starter"])
    assert initialized.exit_code == 0, initialized.stdout
    installed = runner.invoke(app, ["install", "--host", "opencode"])
    assert installed.exit_code == 0, installed.stdout


def test_stock_starter_allowlist_and_deny_order(paths, monkeypatch) -> None:
    _init_team(monkeypatch)

    rules = _rules("orchestrator")
    assert {"action": "subagent", "resource": "*", "effect": "deny"} in rules
    _assert_deny_before_allows(rules)
    allows = _subagent_allows("orchestrator")
    assert allows == [f"gaara-{slug}" for slug in TEAM_DELEGATES]
    assert len(allows) == len(set(allows))
    assert "*" not in allows
    assert "gaara-architect" not in allows
    assert "gaara-git-manager" not in allows

    for slug in OTHER_AGENTS:
        sub = _subagent_rules(slug)
        assert sub == [{"action": "subagent", "resource": "*", "effect": "deny"}], slug


def test_enable_and_disable_change_allowlist(paths, monkeypatch) -> None:
    _init_team(monkeypatch)

    enabled = runner.invoke(app, ["agent", "enable", "builtin/architect", "--yes"])
    assert enabled.exit_code == 0, enabled.stdout
    assert runner.invoke(app, ["install", "--host", "opencode"]).exit_code == 0
    rules = _rules("orchestrator")
    _assert_deny_before_allows(rules)
    allows = _subagent_allows("orchestrator")
    assert len(allows) == 5
    assert "gaara-architect" in allows
    assert "*" not in allows

    disabled = runner.invoke(app, ["agent", "disable", "builtin/tester"])
    assert disabled.exit_code == 0, disabled.stdout
    assert runner.invoke(app, ["install", "--host", "opencode"]).exit_code == 0
    rules = _rules("orchestrator")
    _assert_deny_before_allows(rules)
    allows = _subagent_allows("orchestrator")
    assert "gaara-tester" not in allows
    assert len(allows) == 4
    assert "*" not in allows


def test_all_delegates_disabled_emits_empty_allowlist(paths, monkeypatch) -> None:
    _init_team(monkeypatch)
    for slug in TEAM_DELEGATES + CATALOG_DELEGATES:
        result = runner.invoke(app, ["agent", "disable", f"builtin/{slug}"])
        assert result.exit_code == 0, result.stdout

    installed = runner.invoke(app, ["install", "--host", "opencode"])
    assert installed.exit_code == 0, installed.stdout
    rules = _rules("orchestrator")
    assert _subagent_rules("orchestrator") == [
        {"action": "subagent", "resource": "*", "effect": "deny"}
    ]
    assert _subagent_allows("orchestrator") == []
    assert {"action": "subagent", "resource": "*", "effect": "deny"} in rules


def test_validate_warns_non_fatally_and_strict_fails(paths, monkeypatch) -> None:
    _init_team(monkeypatch)

    result = runner.invoke(app, ["validate"])
    assert result.exit_code == 0, result.stdout
    assert "delegates_to_disabled" in result.stdout
    assert "builtin/architect" in result.stdout
    assert "builtin/git-manager" in result.stdout

    strict = runner.invoke(app, ["validate", "--strict"])
    assert strict.exit_code != 0, strict.stdout
    assert "delegates_to_disabled" in strict.stdout
