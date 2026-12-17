"""F2: OpenCode host-line probe (v2 ``@opencode/cli`` vs v1 ``opencode-ai``) + CLI wiring."""

from __future__ import annotations

import os
import subprocess

import pytest
from typer.testing import CliRunner

from gaara import hostprobe
from gaara.cli import app

runner = CliRunner()


# --- parse_line -------------------------------------------------------------


def test_parse_line_v2_is_supported() -> None:
    line, version, supported = hostprobe.parse_line("opencode v2.2.0")
    assert (line, version, supported) == ("v2", "2.2.0", True)


def test_parse_line_wildcard_major_two_is_v2() -> None:
    assert hostprobe.parse_line("2.x.y").supported is True
    assert hostprobe.parse_line("2.x.y").line == "v2"


def test_parse_line_v1_is_not_supported() -> None:
    assert hostprobe.parse_line("1.19.6") == hostprobe.HostLine("v1", "1.19.6", False)


def test_parse_line_v1_wildcard_is_not_supported() -> None:
    assert hostprobe.parse_line("opencode v1.x").line == "v1"
    assert hostprobe.parse_line("opencode v1.x").supported is False


def test_parse_line_empty_garbage_and_none_are_unknown() -> None:
    for text in ("", "   ", "not a version", None):
        assert hostprobe.parse_line(text) == hostprobe.HostLine("unknown", "", False)


# --- probe ------------------------------------------------------------------


class _Completed:
    def __init__(self, stdout: str, stderr: str = "") -> None:
        self.stdout = stdout
        self.stderr = stderr


def test_probe_missing_binary_is_unknown_without_raising() -> None:
    info = hostprobe.probe(which=lambda name: None)
    assert (info.line, info.supported, info.path) == ("unknown", False, "")


def test_probe_run_failure_is_unknown_without_raising() -> None:
    def _boom(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="opencode", timeout=2)

    info = hostprobe.probe(which=lambda name: "/usr/bin/opencode", run=_boom)
    assert info.line == "unknown"
    assert info.supported is False


def test_probe_parses_version_output() -> None:
    info = hostprobe.probe(
        which=lambda name: "/usr/bin/opencode",
        run=lambda *args, **kwargs: _Completed("opencode v2.2.0\n"),
    )
    assert info.line == "v2"
    assert info.supported is True
    assert info.path == "/usr/bin/opencode"
    assert "v2.2.0" in info.raw


# --- doctor / install wiring ------------------------------------------------


def _fake(
    line: str, version: str, supported: bool, monkeypatch, *, path: str | None = None
) -> None:
    if path is None:
        path = "" if line == "unknown" else f"/usr/bin/{line}"
    probe = hostprobe.HostProbe(line, version, supported, path, version)
    monkeypatch.setattr(hostprobe, "probe", lambda *args, **kwargs: probe)


def test_doctor_unknown_host_keeps_zero_problems(paths, monkeypatch) -> None:
    _fake("unknown", "", False, monkeypatch)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "host: unknown" in result.stdout
    assert "problemas: 0" in result.stdout


def test_doctor_require_v2_fails_on_v1(paths, monkeypatch) -> None:
    _fake("v1", "1.19.6", False, monkeypatch)
    result = runner.invoke(app, ["doctor", "--require-v2"])
    assert result.exit_code != 0
    assert "v1 ignores permissions" in result.stdout


def test_doctor_require_v2_passes_on_v2(paths, monkeypatch) -> None:
    _fake("v2", "2.2.0", True, monkeypatch)
    result = runner.invoke(app, ["doctor", "--require-v2"])
    assert result.exit_code == 0, result.stdout
    assert "host: opencode 2.2.0 (v2)" in result.stdout


def test_install_warns_with_allow_v1_on_v1(paths, monkeypatch) -> None:
    _fake("v1", "1.19.6", False, monkeypatch)
    result = runner.invoke(app, ["install", "--allow-v1"])
    assert result.exit_code == 0, result.stdout
    assert "v1 ignores permissions" in result.stdout


def test_install_v1_aborts_without_allow(paths, monkeypatch) -> None:
    _fake("v1", "1.19.6", False, monkeypatch)
    result = runner.invoke(app, ["install"])
    assert result.exit_code == 2, result.stdout
    assert "v1 ignores permissions" in result.stdout


def test_doctor_v1_counts_as_problem(paths, monkeypatch) -> None:
    _fake("v1", "1.19.6", False, monkeypatch)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 100/100" not in result.stdout
    assert "problemas: 0" not in result.stdout


def test_install_require_v2_aborts_on_unknown(paths, monkeypatch) -> None:
    _fake("unknown", "", False, monkeypatch)
    result = runner.invoke(app, ["install", "--require-v2"])
    assert result.exit_code != 0
    assert "opencode not found" in result.stdout


# --- real stub binary on PATH (no probe monkeypatch) ------------------------


def _stub_opencode(tmp_path, monkeypatch, version: str = "1.19.6"):
    if os.name == "nt":  # pragma: no cover - the stub is a POSIX shell script
        pytest.skip("stub opencode binary is POSIX-only")
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    stub = bindir / "opencode"
    stub.write_text(f"#!/bin/sh\necho {version}\n", encoding="utf-8")
    stub.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ.get('PATH', '')}")
    monkeypatch.delenv("GAARA_OPENCODE_BIN", raising=False)
    return stub


def test_init_starter_v1_stub_warns_and_aborts(paths, tmp_path, monkeypatch) -> None:
    _stub_opencode(tmp_path, monkeypatch)
    result = runner.invoke(app, ["init", "--starter"])
    assert result.exit_code == 2, result.stdout
    assert "v1 ignores permissions" in result.stdout


def test_init_v1_stub_allow_v1_proceeds(paths, tmp_path, monkeypatch) -> None:
    _stub_opencode(tmp_path, monkeypatch)
    result = runner.invoke(app, ["init", "--allow-v1"])
    assert result.exit_code == 0, result.stdout
    assert "v1 ignores permissions" in result.stdout


def test_install_v1_stub_aborts_without_allow(paths, tmp_path, monkeypatch) -> None:
    _stub_opencode(tmp_path, monkeypatch)
    result = runner.invoke(app, ["install"])
    assert result.exit_code == 2, result.stdout
    assert "v1 ignores permissions" in result.stdout


def test_doctor_v1_stub_scores_below_100(paths, tmp_path, monkeypatch) -> None:
    _stub_opencode(tmp_path, monkeypatch)
    result = runner.invoke(app, ["doctor"])
    assert result.exit_code == 0, result.stdout
    assert "saúde: 100/100" not in result.stdout
