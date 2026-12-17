"""``edit`` derivation from the ``write`` capability (docs/SPEC.md §6.1, §14).

``_permission_effects`` turns declared ``agent.yaml`` permissions into host actions and,
when ``write`` is not declared, derives ``edit`` from the ``capabilities`` so an agent
without ``write`` never inherits the host's implicit ``edit: allow``. An explicit
``permissions.write`` always wins.
"""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.adapters.opencode import _permission_effects
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()


def test_no_write_capability_derives_edit_deny() -> None:
    assert _permission_effects({}, ("read",))["edit"] == "deny"


def test_write_capability_derives_edit_allow() -> None:
    assert _permission_effects({}, ("read", "write"))["edit"] == "allow"


def test_declared_write_ask_overrides_derivation() -> None:
    # No ``write`` capability, but an explicit ``write: ask`` wins over the derived deny.
    assert _permission_effects({"write": "ask"}, ("read",))["edit"] == "ask"


def test_declared_write_deny_wins_over_write_capability() -> None:
    assert _permission_effects({"write": "deny"}, ("read", "write"))["edit"] == "deny"


def test_other_actions_map_and_edit_sits_with_them() -> None:
    effects = _permission_effects({"network": "allow", "shell": "ask"}, ("read",))
    assert effects == {
        "webfetch": "allow",
        "websearch": "allow",
        "shell": "ask",
        "edit": "deny",
    }


def test_local_agent_declared_write_ask_reaches_host(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / "editor",
        agent_yaml=(
            "schema_version: 1\n"
            "name: Editor\n"
            "description: declarative write override\n"
            "prompt: PROMPT.md\n"
            "mode: subagent\n"
            "capabilities: [read, shell]\n"
            "permissions:\n"
            "  write: ask\n"
        ),
    )
    result = runner.invoke(app, ["agent", "enable", "local/editor", "--yes", "--apply"])
    assert result.exit_code == 0, result.stdout
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    text = (host / "agents" / "gaara-local-editor.md").read_text(encoding="utf-8")
    assert '  - action: edit\n    resource: "*"\n    effect: ask' in text
