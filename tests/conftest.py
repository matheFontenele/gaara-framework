"""Shared fixtures and helpers.

Local module fixtures (e.g. ``tests/integration/test_slice.py``) still take
precedence; new suites import these instead of duplicating the setup.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from gaara.paths import Paths


def make_symlink(link_path: Path, target: Path, *, target_is_directory: bool = False) -> Path:
    """Create a symlink, skipping the test where the platform forbids it.

    Windows requires privilege (Developer Mode or admin) to create symlinks; a runner
    without it raises OSError/NotImplementedError. Skip instead of failing so the
    rejection assertions still run on POSIX.
    """
    try:
        os.symlink(target, link_path, target_is_directory=target_is_directory)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation not permitted on this platform")
    return link_path


@pytest.fixture(autouse=True)
def _isolate_gaara_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Safety net: every test resolves GAARA dirs under a per-test tmp dir.

    A test that forgets the ``paths`` fixture (and only sets ``GAARA_PACKAGES_HOME``)
    would otherwise resolve config/data/state/opencode against the real HOME and write
    real artifacts. Point all four at a throwaway dir so no test can leak; the ``paths``
    fixture overrides these with its own ``tmp_path`` when requested.
    """
    base = tmp_path_factory.mktemp("gaara-home")
    monkeypatch.setenv("GAARA_CONFIG_HOME", str(base / "config"))
    monkeypatch.setenv("GAARA_DATA_HOME", str(base / "data"))
    monkeypatch.setenv("GAARA_STATE_HOME", str(base / "state"))
    monkeypatch.setenv("GAARA_OPENCODE_CONFIG_HOME", str(base / "opencode"))


@pytest.fixture
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Paths:
    # Isolate from the developer's shell: a stray GAARA_PACKAGES_HOME would make
    # builtins discoverable and leak into tests that assume only local components.
    # Tests that need builtins set it themselves via monkeypatch.
    monkeypatch.delenv("GAARA_PACKAGES_HOME", raising=False)
    monkeypatch.setenv("GAARA_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("GAARA_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("GAARA_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GAARA_OPENCODE_CONFIG_HOME", str(tmp_path / "opencode"))
    resolved = Paths.resolve()
    resolved.ensure()
    return resolved


def write_skill(directory: Path, *, body: str = "# Skill\n", frontmatter: str = "") -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "SKILL.md").write_text(frontmatter + body, encoding="utf-8", newline="\n")
    return directory


def write_agent(
    directory: Path,
    *,
    agent_yaml: str,
    prompt: str = "# Agent\n",
    prompt_name: str = "PROMPT.md",
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "agent.yaml").write_text(agent_yaml, encoding="utf-8", newline="\n")
    (directory / prompt_name).write_text(prompt, encoding="utf-8", newline="\n")
    return directory
