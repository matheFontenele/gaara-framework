"""``agent remove`` must consult the profile and force-clean references (#A).

Repro: an agent enabled in the profile and installed stays ``enabled: true`` after
being removed from the store, so ``validate`` reports ``reference_missing`` and
``doctor`` drops below 100. Without ``--force`` the removal must be refused; with
``--force`` the profile references and the host file must both be reconciled.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.adapters import opencode
from gaara.cli import EXIT_CONFLICT, app
from gaara.paths import Paths

runner = CliRunner()

AGENT_SLUG = "extra"
AGENT_ID = f"local/{AGENT_SLUG}"


def _agent(directory: Path) -> Path:
    return write_agent(
        directory / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Extra\n"
            "description: agente de teste\n"
            "prompt: PROMPT.md\n"
            "tags: [coding]\n"
        ),
    )


def _doctor_score() -> int:
    result = runner.invoke(app, ["doctor", "--host", "opencode"])
    assert result.exit_code == 0, result.stdout
    match = re.search(r"saúde: (\d+)/100", result.stdout)
    assert match is not None, result.stdout
    return int(match.group(1))


def test_remove_refused_then_force_cleans_profile_and_host(paths: Paths, tmp_path: Path) -> None:
    source = _agent(tmp_path)

    assert runner.invoke(app, ["init"]).exit_code == 0
    assert runner.invoke(app, ["agent", "add", str(source)]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["install"]).exit_code == 0
    assert _doctor_score() == 100

    host_file = (
        Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
        / "agents"
        / f"{opencode.host_id_for(AGENT_ID, 'agent')}.md"
    )
    assert host_file.is_file()

    # Without --force the profile reference blocks the removal.
    refused = runner.invoke(app, ["agent", "remove", AGENT_ID])
    assert refused.exit_code == EXIT_CONFLICT, refused.stdout
    assert AGENT_ID in refused.stdout
    assert "enabled in profile" in refused.stdout

    # With --force the profile is cleaned and the host file reconciled away.
    forced = runner.invoke(app, ["agent", "remove", AGENT_ID, "--force"])
    assert forced.exit_code == 0, forced.stdout
    assert "removed from the host" in forced.stdout
    assert not host_file.exists()

    assert runner.invoke(app, ["validate"]).exit_code == 0
    assert _doctor_score() == 100
