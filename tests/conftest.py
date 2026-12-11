"""Shared fixtures and helpers.

Local module fixtures (e.g. ``tests/integration/test_slice.py``) still take
precedence; new suites import these instead of duplicating the setup.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gaara.paths import Paths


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
    (directory / "SKILL.md").write_text(frontmatter + body, encoding="utf-8")
    return directory


def write_agent(
    directory: Path,
    *,
    agent_yaml: str,
    prompt: str = "# Agent\n",
    prompt_name: str = "PROMPT.md",
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "agent.yaml").write_text(agent_yaml, encoding="utf-8")
    (directory / prompt_name).write_text(prompt, encoding="utf-8")
    return directory
