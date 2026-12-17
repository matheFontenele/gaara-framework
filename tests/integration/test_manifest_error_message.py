"""Manifest validation errors must be short and field-mapped, never a pydantic dump (#E).

An ``agent.yaml`` with ``id: meu-revisor`` used to print a raw pydantic
``ValidationError`` (multi-line, docs URL). It must instead name the field and the
expected shape.
"""

from __future__ import annotations

from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()


def test_bad_agent_id_message_is_readable(paths: Paths) -> None:
    directory = write_agent(
        paths.agents_dir / "meu-revisor",
        agent_yaml=(
            "schema_version: 1\n"
            "id: meu-revisor\n"
            "name: Meu Revisor\n"
            "description: revisor de teste\n"
            "prompt: PROMPT.md\n"
        ),
    )

    result = runner.invoke(app, ["agent", "add", str(directory)])

    assert result.exit_code == 2, result.stdout
    assert "pydantic" not in result.stdout
    assert "errors.pydantic.dev" not in result.stdout
    assert "local/meu-revisor" in result.stdout
    assert "invalid_manifest" in result.stdout


def test_missing_name_message_is_readable(paths: Paths) -> None:
    directory = write_agent(
        paths.agents_dir / "sem-nome",
        agent_yaml=("schema_version: 1\ndescription: revisor de teste\nprompt: PROMPT.md\n"),
    )

    result = runner.invoke(app, ["agent", "add", str(directory)])

    assert result.exit_code == 2, result.stdout
    assert "pydantic" not in result.stdout
    assert "name: obrigatório" in result.stdout
