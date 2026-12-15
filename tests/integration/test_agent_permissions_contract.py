"""Enforcement contract: the generated host agents pin edit/subagent/shell/network/skill.

``init --starter`` materializes one ``.md`` per builtin agent under the OpenCode config.
This test reads every generated file's YAML frontmatter ``permissions:`` list and checks
the full rule set against a per-agent expectation table, so a regression names the agent.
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

# All 10 builtin agents. `orchestrator` is the only primary; the other 9 are subagents.
AGENT_SLUGS = (
    "orchestrator",
    "explorer",
    "implementer",
    "security",
    "tester",
    "researcher",
    "reviewer",
    "designer",
    "debugger",
    "docs-writer",
)

# ``edit`` (host action for ``write``) and ``subagent`` expectations. A missing ``edit``
# key means "no edit rule emitted" (implicit host allow); the other 7 agents keep that.
EXPECTED_EDIT: dict[str, str] = {
    "explorer": "deny",
    "researcher": "deny",
    "orchestrator": "deny",
}
EXPECTED_SUBAGENT: dict[str, str] = {
    slug: ("allow" if slug == "orchestrator" else "deny") for slug in AGENT_SLUGS
}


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


def _has(rules: list[dict[str, str]], action: str, resource: str, effect: str) -> bool:
    return {"action": action, "resource": resource, "effect": effect} in rules


@pytest.fixture
def host_agents(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    result = CliRunner().invoke(app, ["init", "--starter"])
    assert result.exit_code == 0, result.stdout


def test_edit_rules(host_agents) -> None:
    for slug in AGENT_SLUGS:
        rules = _rules(slug)
        expected = EXPECTED_EDIT.get(slug)
        if expected is None:
            assert not any(r["action"] == "edit" for r in rules), f"{slug}: unexpected edit rule"
        else:
            assert _has(rules, "edit", "*", expected), f"{slug}: missing edit {expected}"


def test_subagent_rules(host_agents) -> None:
    for slug in AGENT_SLUGS:
        expected = EXPECTED_SUBAGENT[slug]
        assert _has(_rules(slug), "subagent", "*", expected), f"{slug}: missing subagent {expected}"


def test_shell_rules(host_agents) -> None:
    for slug in AGENT_SLUGS:
        expected = "deny" if slug == "researcher" else "ask"
        assert _has(_rules(slug), "shell", "*", expected), f"{slug}: missing shell {expected}"


def test_network_rules(host_agents) -> None:
    for slug in AGENT_SLUGS:
        rules = _rules(slug)
        expected = "allow" if slug == "researcher" else "deny"
        for action in ("webfetch", "websearch"):
            assert _has(rules, action, "*", expected), f"{slug}: missing {action} {expected}"


def test_skill_rules(host_agents) -> None:
    for slug in AGENT_SLUGS:
        rules = _rules(slug)
        assert _has(rules, "skill", "*", "deny"), f"{slug}: missing skill wildcard deny"
        allowed = [r for r in rules if r["action"] == "skill" and r["resource"] != "*"]
        assert allowed == [{"action": "skill", "resource": f"g-{slug}", "effect": "allow"}], (
            f"{slug}: ambiguous skill allow rules: {allowed}"
        )
