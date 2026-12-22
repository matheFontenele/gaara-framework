"""Install the GAARA-authored OpenCode TUI plugin into the host (opt-in).

The normal ``gaara install`` never edits the user's OpenCode configuration
(``adapters/opencode`` boundary). This module backs the explicit
``gaara plugin install|uninstall`` command, the only place that touches host
config — idempotently, with a one-time backup, and preserving other entries.

The plugin itself (``src/gaara/plugin/opencode/tui.tsx`` + ``agents.mjs``) only
reads host data at runtime; this module just copies those files and adds the
``file://<dir>`` entry to ``cli.json`` ``plugins`` (TUI-only plugins live there).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

from gaara.fsutil import atomic_write_bytes, atomic_write_text
from gaara.paths import Paths

PLUGIN_ID = "gaara-panel"
PLUGIN_FILES = ("tui.tsx", "agents.mjs")
CONFIG_FILE = "cli.json"
BACKUP_SUFFIX = ".gaara-bak"
RUNNER_FILE = "runner.json"


def plugin_source_dir() -> Path:
    """The plugin files shipped inside the installed package."""
    return Path(__file__).resolve().parent / "plugin" / "opencode"


def runner_command() -> list[str]:
    """How the panel plugin invokes GAARA: the console script, else ``python -m gaara``.

    The plugin runs in the host (JS) and shells out to the CLI; ``python -m gaara``
    works because ``src/gaara/__main__.py`` exists.
    """
    found = shutil.which("gaara")
    if found:
        return [found]
    return [sys.executable, "-m", "gaara"]


def runner_env() -> dict[str, str]:
    """GAARA_PACKAGES_HOME to forward into the runner, only when it points at a dir."""
    pack = os.environ.get("GAARA_PACKAGES_HOME")
    if not pack:
        return {}
    resolved = Path(pack).expanduser().resolve()
    if not resolved.is_dir():
        return {}
    return {"GAARA_PACKAGES_HOME": str(resolved)}


def managed_plugin_dir(paths: Paths) -> Path:
    """Where GAARA keeps its copy of the plugin on the host side."""
    return paths.host_dir / "plugins" / PLUGIN_ID


def plugin_url(paths: Paths) -> str:
    return "file://" + str(managed_plugin_dir(paths))


def _load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise RuntimeError(
            f"cannot parse {path}: {error}. GAARA did not modify it; fix the JSON "
            "(comments and trailing commas are not allowed) and retry"
        ) from error
    if not isinstance(data, dict):
        raise RuntimeError(f"{path}: expected a JSON object")
    return data


def _plugins_list(data: dict, path: Path) -> list:
    plugins = data.get("plugins", [])
    if plugins is None:
        return []
    if not isinstance(plugins, list):
        raise RuntimeError(f"{path}: 'plugins' is not a list")
    return plugins


def _backup(path: Path) -> None:
    if not path.exists():
        return
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)


def _write_config(path: Path, data: dict) -> None:
    _backup(path)
    atomic_write_text(path, json.dumps(data, indent=2) + "\n")


def _backup_matches(data: dict, backup_path: Path) -> bool:
    """True when ``data`` equals the backed-up original, so it can be restored verbatim."""
    if not backup_path.is_file():
        return False
    try:
        original = json.loads(backup_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return original == data


def install(paths: Paths, *, config_dir: Path, dry_run: bool = False) -> list[str]:
    """Copy the plugin files and ensure the ``file://`` entry in ``cli.json``."""
    source = plugin_source_dir()
    missing = [name for name in PLUGIN_FILES if not (source / name).is_file()]
    if missing:
        raise RuntimeError(f"plugin source files missing: {', '.join(missing)}")
    dest = managed_plugin_dir(paths)
    cli_path = config_dir / CONFIG_FILE
    url = plugin_url(paths)
    data = _load_config(cli_path)
    plugins = _plugins_list(data, cli_path)

    ops: list[str] = [f"copy {source} -> {dest}"]
    ops.append(f"write {dest / RUNNER_FILE}")
    if url in plugins:
        ops.append(f"noop {url} already registered")
    else:
        ops.append(f"add {url} to {cli_path}")
    if dry_run:
        return ops

    dest.mkdir(parents=True, exist_ok=True)
    for name in PLUGIN_FILES:
        shutil.copy2(source / name, dest / name)
    payload: dict[str, object] = {"command": runner_command()}
    env = runner_env()
    if env:
        payload["env"] = env
    atomic_write_text(dest / RUNNER_FILE, json.dumps(payload, indent=2) + "\n")

    if url not in plugins:
        data["plugins"] = [*plugins, url]
        _write_config(cli_path, data)
    return ops


def uninstall(paths: Paths, *, config_dir: Path, dry_run: bool = False) -> list[str]:
    """Remove only GAARA's ``file://`` entry and its managed files.

    Restores the pre-install ``cli.json`` byte-for-byte (and drops the backup) when the
    only change is GAARA's own entry. Any other user edit is preserved; the backup is
    dropped anyway since it no longer represents the file. If install created
    ``cli.json`` and nothing remains, the file itself is removed.
    """
    dest = managed_plugin_dir(paths)
    cli_path = config_dir / CONFIG_FILE
    backup_path = cli_path.with_name(cli_path.name + BACKUP_SUFFIX)
    url = plugin_url(paths)
    data = _load_config(cli_path)
    plugins = _plugins_list(data, cli_path)

    ops: list[str] = []
    registered = url in plugins
    ops.append(f"remove {url} from {cli_path}" if registered else f"noop {url} not registered")
    if dest.exists():
        ops.append(f"remove {dest}")
    else:
        ops.append(f"noop {dest} absent")
    if dry_run:
        return ops

    if registered:
        remaining = [plugin for plugin in plugins if plugin != url]
        candidate = {key: value for key, value in data.items() if key != "plugins"}
        if remaining:
            candidate["plugins"] = remaining
        if _backup_matches(candidate, backup_path):
            atomic_write_bytes(cli_path, backup_path.read_bytes())
            backup_path.unlink()
        else:
            had_backup = backup_path.is_file()
            if remaining:
                data["plugins"] = remaining
            else:
                data.pop("plugins", None)
            if had_backup:
                backup_path.unlink()
            if data == {} and not had_backup:
                cli_path.unlink()
            else:
                atomic_write_text(cli_path, json.dumps(data, indent=2) + "\n")
    if dest.exists():
        shutil.rmtree(dest)
    return ops
