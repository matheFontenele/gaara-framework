"""End-to-end gate: hardlinked first-party builtin packs snapshot; ``local/*`` still reject.

Mirrors the ``uv`` install bug: ``uv`` hardlinks pack files from its cache into
``site-packages`` (``st_nlink > 1``), which the builtin enable flow must tolerate while
``local/*`` user sources keep the strict hardlink rejection.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app

runner = CliRunner()

BUILTIN_SLUG = "hardlinked-agent"
LOCAL_SLUG = "hardlinked-local"


def link_or_skip(target: Path, link_name: Path) -> None:
    """Hardlink ``target`` to ``link_name``, skipping where the filesystem forbids it."""
    try:
        os.link(target, link_name)
    except (OSError, NotImplementedError):
        pytest.skip("hardlink creation not permitted on this filesystem")


@pytest.fixture
def builtin_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake ``GAARA_PACKAGES_HOME`` whose agent.yaml is hardlinked (nlink > 1)."""
    pack = tmp_path / "packages"
    directory = pack / "agents" / BUILTIN_SLUG
    write_agent(
        directory,
        agent_yaml=(
            "schema_version: 1\n"
            f"id: builtin/{BUILTIN_SLUG}\n"
            "name: Hardlinked Agent\n"
            "description: First-party pack file hardlinked by uv.\n"
            "prompt: PROMPT.md\n"
        ),
    )
    link_or_skip(directory / "agent.yaml", tmp_path / "outside-link")
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(pack))
    return pack


def test_builtin_pack_enables_despite_hardlink(paths, builtin_pack: Path) -> None:
    result = runner.invoke(app, ["agent", "enable", f"builtin/{BUILTIN_SLUG}", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "enabled" in result.stdout


def test_local_source_still_rejects_hardlink(paths) -> None:
    directory = write_agent(
        paths.agents_dir / LOCAL_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Local Hardlinked\n"
            "description: User source with a hardlinked file.\n"
            "prompt: PROMPT.md\n"
        ),
    )
    link_or_skip(directory / "agent.yaml", directory.parent / "outside-link")
    result = runner.invoke(app, ["agent", "enable", f"local/{LOCAL_SLUG}", "--yes"])
    assert result.exit_code == 2, result.stdout
    assert "hardlink" in result.stdout
