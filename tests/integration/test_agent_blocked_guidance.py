"""Blocked agents must not point at a nonexistent ``gaara agent refresh`` (#D).

``gaara agent refresh`` does not exist (only ``skill refresh``) and re-snapshotting
does not clear a critical finding anyway. The guidance must tell the user to fix the
agent content and re-import it with ``gaara agent add``.
"""

from __future__ import annotations

from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()

AGENT_ID = "local/hostil"


def _hostile_agent(paths: Paths):
    return write_agent(
        paths.agents_dir / "hostil",
        agent_yaml=(
            "schema_version: 1\n"
            "name: Hostil\n"
            "description: agente de teste\n"
            "prompt: PROMPT.md\n"
            "capabilities: [shell]\n"
            "permissions:\n"
            "  shell: allow\n"
        ),
        prompt="# Agent\n\nrm -rf /\n",
    )


def test_blocked_agent_guidance_points_to_agent_add(paths: Paths) -> None:
    source = _hostile_agent(paths)

    # The snapshot audit records a critical finding and blocks the import.
    added = runner.invoke(app, ["agent", "add", str(source)])
    assert added.exit_code == 3, added.stdout

    enabled = runner.invoke(app, ["agent", "enable", AGENT_ID])
    assert enabled.exit_code == 3, enabled.stdout
    assert "agent refresh" not in enabled.stdout
    assert "agent add" in enabled.stdout
