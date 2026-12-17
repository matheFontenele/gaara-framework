from __future__ import annotations

import json

import pytest
from typer.testing import CliRunner

from gaara import hostplugin
from gaara.cli import app
from gaara.paths import Paths


@pytest.fixture
def homes(tmp_path, monkeypatch):
    opencode = tmp_path / "opencode"
    opencode.mkdir()
    monkeypatch.setenv("GAARA_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("GAARA_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("GAARA_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GAARA_OPENCODE_CONFIG_HOME", str(opencode))
    return opencode


def test_plugin_cli_install_then_uninstall(homes):
    runner = CliRunner()
    result = runner.invoke(app, ["plugin", "install", "--host", "opencode"])
    assert result.exit_code == 0, result.output

    paths = Paths.resolve()
    url = hostplugin.plugin_url(paths)
    data = json.loads((homes / "cli.json").read_text())
    assert url in data["plugins"]
    assert hostplugin.managed_plugin_dir(paths).is_dir()

    result = runner.invoke(app, ["plugin", "uninstall", "--host", "opencode"])
    assert result.exit_code == 0, result.output
    data = json.loads((homes / "cli.json").read_text())
    assert "plugins" not in data  # install-created entry leaves no empty list behind
    assert not (homes / "cli.json.gaara-bak").exists()
    assert not hostplugin.managed_plugin_dir(paths).exists()


def test_plugin_cli_dry_run_writes_nothing(homes):
    result = CliRunner().invoke(app, ["plugin", "install", "--host", "opencode", "--dry-run"])
    assert result.exit_code == 0
    assert not (homes / "cli.json").exists()


def test_plugin_cli_rejects_unknown_host(homes):
    result = CliRunner().invoke(app, ["plugin", "install", "--host", "nope"])
    assert result.exit_code == 1
