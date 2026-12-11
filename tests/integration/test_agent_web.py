"""A manifest with network reaches the generated OpenCode agent (web)."""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador-web"
AGENT_ID = f"local/{AGENT_SLUG}"


def test_web_agent_materializes_permission(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador Web\n"
            "description: pesquisa externa\n"
            "prompt: PROMPT.md\n"
            "mode: subagent\n"
            "tools: [webfetch, websearch]\n"
            "permissions:\n"
            "  network: allow\n"
        ),
    )
    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"])
    assert result.exit_code == 0, result.stdout
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    text = (host / "agents" / "gaara-local-pesquisador-web.md").read_text(encoding="utf-8")
    assert "tools:" not in text  # legacy field dropped by opencode v2.2.0
    assert "  webfetch: true" not in text
    assert "  websearch: true" not in text
    assert "  - action: webfetch" in text
    assert "  - action: websearch" in text
    assert "    effect: allow" in text
    assert "permission:" not in text  # singular key is ignored by opencode v2.2.0
