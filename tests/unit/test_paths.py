"""Paths.resolve() per-OS defaults: XDG on POSIX, APPDATA/LOCALAPPDATA on Windows."""

from __future__ import annotations

import os
import sys

import pytest

from gaara import paths

_GAARA = ("GAARA_CONFIG_HOME", "GAARA_DATA_HOME", "GAARA_STATE_HOME")
_XDG = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME")


def _resolve(monkeypatch, os_name: str, env: dict[str, str]) -> paths.Paths:
    # Clear everything the resolver reads so the host env cannot leak in.
    for key in (*_GAARA, *_XDG, "APPDATA", "LOCALAPPDATA"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    # Branch is evaluated at call time, so patching os.name needs no reload.
    monkeypatch.setattr(os, "name", os_name)
    return paths.Paths.resolve()


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pathlib")
def test_env_override_wins_posix(monkeypatch, tmp_path) -> None:
    p = _resolve(monkeypatch, "posix", {"GAARA_CONFIG_HOME": str(tmp_path / "c")})
    assert p.config == tmp_path / "c"


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pathlib")
def test_posix_xdg_default(monkeypatch, tmp_path) -> None:
    xdg = tmp_path / "xdg"
    p = _resolve(monkeypatch, "posix", {"XDG_CONFIG_HOME": str(xdg)})
    assert p.config == xdg / "gaara"


def test_windows_defaults(monkeypatch, tmp_path) -> None:
    roaming = tmp_path / "Roaming"
    local = tmp_path / "Local"
    p = _resolve(monkeypatch, "nt", {"APPDATA": str(roaming), "LOCALAPPDATA": str(local)})
    assert p.config == roaming / "gaara"
    assert p.data == local / "gaara" / "data"
    assert p.state == local / "gaara" / "state"


def test_windows_env_override_wins(monkeypatch, tmp_path) -> None:
    override = tmp_path / "c"
    p = _resolve(
        monkeypatch,
        "nt",
        {
            "APPDATA": str(tmp_path / "Roaming"),
            "LOCALAPPDATA": str(tmp_path / "Local"),
            "GAARA_CONFIG_HOME": str(override),
        },
    )
    assert p.config == override


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX pathlib")
def test_posix_ignores_appdata(monkeypatch, tmp_path) -> None:
    xdg = tmp_path / "xdg"
    p = _resolve(
        monkeypatch,
        "posix",
        {"XDG_CONFIG_HOME": str(xdg), "APPDATA": str(tmp_path / "Roaming")},
    )
    assert p.config == xdg / "gaara"
