"""``opencode_config_dir()`` on Windows: same ``~/.config/opencode`` as POSIX.

OpenCode reads ``~/.config/opencode`` (``%USERPROFILE%\\.config\\opencode``) on every
platform and honors ``XDG_CONFIG_HOME``; ``%APPDATA%``/``%LOCALAPPDATA%`` are never read.
``os.name`` is faked to ``nt`` so the assertions lock the branch on a POSIX host too.
"""

from __future__ import annotations

import os
from pathlib import Path

from gaara import paths


def _config_dir(monkeypatch, env: dict[str, str]) -> Path:
    # Clear everything the resolver reads so the host env cannot leak in.
    for key in ("GAARA_OPENCODE_CONFIG_HOME", "XDG_CONFIG_HOME", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(os, "name", "nt")
    return paths.opencode_config_dir()


def test_windows_default_uses_dot_config(monkeypatch) -> None:
    home = Path.home()
    assert _config_dir(monkeypatch, {}) == home / ".config" / "opencode"


def test_windows_honors_xdg_config_home(monkeypatch, tmp_path) -> None:
    xdg = tmp_path / "xdg"
    assert _config_dir(monkeypatch, {"XDG_CONFIG_HOME": str(xdg)}) == xdg / "opencode"


def test_windows_env_override_wins(monkeypatch, tmp_path) -> None:
    override = tmp_path / "opencode"
    env = {"GAARA_OPENCODE_CONFIG_HOME": str(override), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    assert _config_dir(monkeypatch, env) == override


def test_windows_ignores_appdata(monkeypatch, tmp_path) -> None:
    home = Path.home()
    env = {"APPDATA": str(tmp_path / "Roaming"), "LOCALAPPDATA": str(tmp_path / "Local")}
    assert _config_dir(monkeypatch, env) == home / ".config" / "opencode"
