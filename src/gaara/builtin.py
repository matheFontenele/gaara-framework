"""Builtin component roots (docs/SPEC.md §2.1).

Builtin components ship inside the wheel under ``gaara/_packages`` (agents, skills,
profiles). ``GAARA_PACKAGES_HOME`` overrides that root with a custom/dev pack. Always
inside the package or the explicit override dir — no repo-relative guessing, so
discovery stays deterministic in tests.
"""

from __future__ import annotations

import os
from pathlib import Path

from gaara import models

_BUNDLED_ROOT = Path(__file__).resolve().parent / "_packages"


def package_root() -> Path | None:
    """The active pack root: ``GAARA_PACKAGES_HOME`` (override) else the bundled
    ``gaara/_packages`` shipped in the wheel, else ``None``. Always inside the package
    or the explicit override dir — no repo-relative guessing."""
    value = os.environ.get("GAARA_PACKAGES_HOME")
    if value:
        root = Path(value).expanduser()
        if root.is_dir():
            return root
    return _BUNDLED_ROOT if _BUNDLED_ROOT.is_dir() else None


def _subdirs(root: Path | None, group: str, marker: str) -> list[Path]:
    if root is None:
        return []
    base = root / group
    if not base.is_dir():
        return []
    return sorted(
        entry for entry in base.iterdir() if entry.is_dir() and (entry / marker).is_file()
    )


def agent_dirs(root: Path | None = None) -> list[Path]:
    """Sorted ``<root>/agents/*`` dirs containing ``agent.yaml``."""
    return _subdirs(package_root() if root is None else root, "agents", "agent.yaml")


def skill_dirs(root: Path | None = None) -> list[Path]:
    """Sorted ``<root>/skills/*`` dirs containing ``SKILL.md``."""
    return _subdirs(package_root() if root is None else root, "skills", "SKILL.md")


def component_dirs(kind: models.Kind, root: Path | None = None) -> list[Path]:
    """Dispatch to :func:`agent_dirs` / :func:`skill_dirs`."""
    return agent_dirs(root) if kind is models.Kind.agent else skill_dirs(root)
