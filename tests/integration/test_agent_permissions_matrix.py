"""Authoritative permission matrix: generated host rules equal the expected table.

Every builtin agent is enabled, its ``builtin/g-<slug>`` skill assigned and the host
materialized; each generated ``.md`` frontmatter ``permissions:`` list must match the
matrix below exactly (wildcard rules in pinned order, scoped globs, delegation block,
skill block). Also asserts the read-only agents can never edit/write and ask for shell.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import opencode_config_dir

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
runner = CliRunner()

# Wildcard rules per agent (``resource: "*"``); orchestrator's subagent allowlist is
# emitted separately below. Read-only agents carry no ``write``/``edit`` allow.
EXPECTED_WILDCARD: dict[str, dict[str, str]] = {
    "orchestrator": {
        "edit": "deny",
        "shell": "ask",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "explorer": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "implementer": {
        "edit": "allow",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "security": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "tester": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "researcher": {
        "edit": "deny",
        "shell": "deny",
        "subagent": "deny",
        "webfetch": "allow",
        "websearch": "allow",
    },
    "reviewer": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "designer": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "debugger": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "docs-writer": {
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "architect": {
        "read": "allow",
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
    "git-manager": {
        "read": "allow",
        "edit": "deny",
        "shell": "ask",
        "subagent": "deny",
        "webfetch": "deny",
        "websearch": "deny",
    },
}

EXPECTED_SCOPED_EDIT: dict[str, tuple[str, ...]] = {
    "tester": ("tests/*", "*/tests/*"),
    "docs-writer": ("docs/*", "*/docs/*"),
}
EXPECTED_SCOPED_SHELL: dict[str, tuple[tuple[str, str], ...]] = {
    "git-manager": (
        ("git status*", "allow"),
        ("git diff*", "allow"),
        ("git commit*", "ask"),
        ("git push*", "deny"),
        ("*--force*", "deny"),
    ),
}
ORCHESTRATOR_ALLOW = (
    "explorer",
    "implementer",
    "security",
    "tester",
    "researcher",
    "reviewer",
    "designer",
    "debugger",
    "docs-writer",
    "architect",
    "git-manager",
)
READ_ONLY = ("explorer", "architect", "reviewer", "security", "debugger", "designer")
EMIT_ORDER = ("read", "edit", "shell", "subagent", "webfetch", "websearch")


def _expected_rules(slug: str) -> list[dict[str, str]]:
    rules: list[dict[str, str]] = []
    wildcard = EXPECTED_WILDCARD[slug]
    for action in EMIT_ORDER:
        if action == "subagent" and slug == "orchestrator":
            continue
        effect = wildcard.get(action)
        if effect is not None:
            rules.append({"action": action, "resource": "*", "effect": effect})
        if action == "edit":
            for pattern in EXPECTED_SCOPED_EDIT.get(slug, ()):
                rules.append({"action": "edit", "resource": pattern, "effect": "allow"})
        if action == "shell":
            for pattern, effect in EXPECTED_SCOPED_SHELL.get(slug, ()):
                rules.append({"action": "shell", "resource": pattern, "effect": effect})
    if slug == "orchestrator":
        rules.append({"action": "subagent", "resource": "*", "effect": "deny"})
        for target in ORCHESTRATOR_ALLOW:
            rules.append({"action": "subagent", "resource": f"gaara-{target}", "effect": "allow"})
    rules.append({"action": "skill", "resource": "*", "effect": "deny"})
    rules.append({"action": "skill", "resource": f"g-{slug}", "effect": "allow"})
    return rules


def _rules(agent_slug: str) -> list[dict[str, str]]:
    path = opencode_config_dir() / "agents" / f"gaara-{agent_slug}.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path}: frontmatter must open the file"
    _, _, rest = text.partition("---\n")
    frontmatter, _, _ = rest.partition("\n---")
    return yaml.safe_load(frontmatter)["permissions"]


def test_permission_matrix_matches_generated_artifacts(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init", "--starter"]).exit_code == 0
    for slug in EXPECTED_WILDCARD:
        enabled = runner.invoke(app, ["agent", "enable", f"builtin/{slug}", "--yes"])
        assert enabled.exit_code == 0, enabled.stdout
        assigned = runner.invoke(
            app,
            ["agent", "skills", "add", f"builtin/{slug}", f"builtin/g-{slug}", "--apply", "--yes"],
        )
        assert assigned.exit_code == 0, assigned.stdout
    installed = runner.invoke(app, ["install", "--host", "opencode"])
    assert installed.exit_code == 0, installed.stdout

    for slug in EXPECTED_WILDCARD:
        rules = _rules(slug)
        assert rules == _expected_rules(slug), slug

    for slug in READ_ONLY:
        rules = _rules(slug)
        assert not any(
            rule["action"] in {"edit", "write"} and rule["effect"] == "allow" for rule in rules
        ), f"{slug}: read-only agent must not allow edit/write"
        assert {"action": "shell", "resource": "*", "effect": "ask"} in rules, slug
