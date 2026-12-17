from __future__ import annotations

import json

import pytest

from gaara import hostplugin
from gaara.paths import Paths


def _paths(tmp_path) -> Paths:
    return Paths(config=tmp_path / "cfg", data=tmp_path / "data", state=tmp_path / "state")


def test_install_copies_files_and_is_idempotent(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    (config_dir / "cli.json").write_text('{\n  "plugins": ["file:///x/orca.js"]\n}\n')

    assert hostplugin.install(paths, config_dir=config_dir) != []
    dest = hostplugin.managed_plugin_dir(paths)
    assert dest.is_dir()
    assert {p.name for p in dest.iterdir()} == {"tui.tsx", "agents.mjs", "runner.json"}
    runner = json.loads((dest / "runner.json").read_text())
    assert isinstance(runner["command"], list) and runner["command"]

    hostplugin.install(paths, config_dir=config_dir)  # second time
    data = json.loads((config_dir / "cli.json").read_text())
    url = hostplugin.plugin_url(paths)
    assert data["plugins"].count(url) == 1
    assert "file:///x/orca.js" in data["plugins"]  # third-party preserved
    assert (config_dir / "cli.json.gaara-bak").is_file()


def test_uninstall_removes_only_gaara(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    (config_dir / "cli.json").write_text('{"plugins": ["file:///x/orca.js"]}')

    hostplugin.install(paths, config_dir=config_dir)
    hostplugin.uninstall(paths, config_dir=config_dir)

    data = json.loads((config_dir / "cli.json").read_text())
    assert data["plugins"] == ["file:///x/orca.js"]
    assert not hostplugin.managed_plugin_dir(paths).exists()


def test_install_creates_cli_when_absent(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    hostplugin.install(paths, config_dir=config_dir)
    data = json.loads((config_dir / "cli.json").read_text())
    assert data["plugins"] == [hostplugin.plugin_url(paths)]
    assert not (config_dir / "cli.json.gaara-bak").exists()  # nothing to back up


def test_invalid_config_does_not_corrupt(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    original = "{ not json"
    (config_dir / "cli.json").write_text(original)

    try:
        hostplugin.install(paths, config_dir=config_dir)
    except RuntimeError:
        pass
    else:  # pragma: no cover
        raise AssertionError("expected RuntimeError on unparseable config")

    assert (config_dir / "cli.json").read_text() == original
    assert not hostplugin.managed_plugin_dir(paths).exists()


def test_dry_run_writes_nothing(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    ops = hostplugin.install(paths, config_dir=config_dir, dry_run=True)
    assert ops
    assert not (config_dir / "cli.json").exists()
    assert not hostplugin.managed_plugin_dir(paths).exists()


def test_install_then_uninstall_restores_user_config(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    cli_path = config_dir / "cli.json"
    original = '{\n  "plugins": ["file:///x/orca.js"],\n  "theme": "dark"\n}\n'
    cli_path.write_text(original, encoding="utf-8")

    hostplugin.install(paths, config_dir=config_dir)
    hostplugin.uninstall(paths, config_dir=config_dir)

    assert cli_path.read_text(encoding="utf-8") == original
    assert not (config_dir / "cli.json.gaara-bak").exists()


def test_uninstall_created_config_drops_empty_plugins_key(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()

    hostplugin.install(paths, config_dir=config_dir)
    hostplugin.uninstall(paths, config_dir=config_dir)

    assert json.loads((config_dir / "cli.json").read_text()) == {}
    assert not (config_dir / "cli.json.gaara-bak").exists()


def test_comment_config_error_is_readable_and_fails_safe(tmp_path):
    paths = _paths(tmp_path)
    config_dir = tmp_path / "opencode"
    config_dir.mkdir()
    cli_path = config_dir / "cli.json"
    original = '{\n  // comments are not JSON\n  "plugins": []\n}\n'
    cli_path.write_text(original, encoding="utf-8")

    with pytest.raises(RuntimeError) as excinfo:
        hostplugin.install(paths, config_dir=config_dir)

    message = str(excinfo.value)
    assert "cli.json" in message
    assert "did not modify" in message
    assert cli_path.read_text(encoding="utf-8") == original
