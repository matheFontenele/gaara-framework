"""Filesystem layout resolution (XDG on POSIX, APPDATA/LOCALAPPDATA on Windows).

Every path is resolved at call time so tests can point ``GAARA_*_HOME`` at a tmp dir
without touching a real user profile. The Windows/POSIX branch keys on ``os.name``
at call time (not at import) so tests can monkeypatch it without a reload.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

APP = "gaara"

# Concrete host path class (PosixPath/WindowsPath). Captured once so that faking
# ``os.name`` in tests exercises the env-var branch without switching pathlib's
# class, which stays the real one for the running host.
_Path = type(Path())


def _home(env_var: str, xdg_var: str, fallback: str) -> Path:
    if value := os.environ.get(env_var):
        return Path(value).expanduser()
    if value := os.environ.get(xdg_var):
        return Path(value).expanduser() / APP
    return Path.home() / fallback / APP


def _win_base(env_var: str, fallback: tuple[str, ...]) -> Path:
    if value := os.environ.get(env_var):
        return _Path(value).expanduser()
    return _Path.home().joinpath(*fallback)


def _win_home(env_var: str, base: Path, *subdirs: str) -> Path:
    if value := os.environ.get(env_var):
        return _Path(value).expanduser()
    return base.joinpath(*subdirs)


@dataclass(frozen=True, slots=True)
class Paths:
    """Resolved GAARA directories."""

    config: Path
    data: Path
    state: Path

    @classmethod
    def resolve(cls) -> Paths:
        if os.name == "nt":
            roaming = _win_base("APPDATA", ("AppData", "Roaming"))
            local = _win_base("LOCALAPPDATA", ("AppData", "Local"))
            return cls(
                config=_win_home("GAARA_CONFIG_HOME", roaming, APP),
                data=_win_home("GAARA_DATA_HOME", local, APP, "data"),
                state=_win_home("GAARA_STATE_HOME", local, APP, "state"),
            )
        return cls(
            config=_home("GAARA_CONFIG_HOME", "XDG_CONFIG_HOME", ".config"),
            data=_home("GAARA_DATA_HOME", "XDG_DATA_HOME", ".local/share"),
            state=_home("GAARA_STATE_HOME", "XDG_STATE_HOME", ".local/state"),
        )

    # --- drop-in roots -----------------------------------------------------
    @property
    def skills_dir(self) -> Path:
        return self.config / "skills"

    @property
    def agents_dir(self) -> Path:
        return self.config / "agents"

    # --- content store -----------------------------------------------------
    @property
    def store_root(self) -> Path:
        return self.data / "store" / "sha256"

    # --- mutable state -----------------------------------------------------
    @property
    def components_dir(self) -> Path:
        return self.state / "components"

    @property
    def locks_dir(self) -> Path:
        return self.state / "locks"

    @property
    def host_dir(self) -> Path:
        return self.state / "host" / "opencode"

    def ensure(self) -> None:
        for path in (
            self.skills_dir,
            self.agents_dir,
            self.store_root,
            self.components_dir,
            self.locks_dir,
            self.host_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)


def opencode_config_dir() -> Path:
    """Where the OpenCode host reads its config. Overridable for tests.

    OpenCode reads ``~/.config/opencode`` on every platform, Windows included
    (``%USERPROFILE%\\.config\\opencode``), and honors ``XDG_CONFIG_HOME`` everywhere.
    It never reads ``%APPDATA%``/``%LOCALAPPDATA%``; ``GAARA_OPENCODE_CONFIG_HOME``
    overrides all of it.
    """
    if value := os.environ.get("GAARA_OPENCODE_CONFIG_HOME"):
        return _Path(value).expanduser()
    if value := os.environ.get("XDG_CONFIG_HOME"):
        return _Path(value).expanduser() / "opencode"
    return _Path.home() / ".config" / "opencode"
