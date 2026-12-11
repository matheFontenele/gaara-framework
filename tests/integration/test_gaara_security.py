"""Phase 6: packaged builtin/gaara-security skill (verbatim migration, v3.18.0).

The package is exported from the released commit ``dae5746`` of the source repo, so
verbatim checks compare against the committed git blob (not the possibly-dirty
working tree). Verifies the component is a valid GAARA skill within SPEC §4.2 limits,
that ``SKILL.md`` and scripts are preserved byte-for-byte, and that the Security
Engine scans it without executing anything.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from gaara import manifest, security, store
from gaara.paths import Paths

REPO_ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = REPO_ROOT / "packages" / "skills" / "gaara-security"
SOURCE_DIR = Path("/home/matheus/gaara-skill")
RELEASE_COMMIT = "dae5746"


def _git_show(path: str) -> bytes | None:
    """Return the released-commit blob for ``path``, or None if unavailable."""
    git = shutil.which("git")
    if git is None:
        return None
    try:
        result = subprocess.run(  # noqa: S603 - fixed argv, trusted source repo
            [git, "-C", str(SOURCE_DIR), "show", f"{RELEASE_COMMIT}:{path}"],
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout


def _source_bytes(path: str) -> bytes:
    """Released blob if available, else the working-tree file; skip if neither."""
    blob = _git_show(path)
    if blob is not None:
        return blob
    candidate = SOURCE_DIR / path
    if candidate.is_file():
        return candidate.read_bytes()
    pytest.skip(f"source unavailable (no git and no {candidate})")


def test_load_skill() -> None:
    meta = manifest.load_skill(PKG_DIR)
    assert meta.slug == "gaara-security"
    assert "security" in meta.tags


def test_skill_md_verbatim() -> None:
    assert (PKG_DIR / "SKILL.md").read_bytes() == _source_bytes("SKILL.md")


def test_scripts_preserved_verbatim() -> None:
    packaged = PKG_DIR / "scripts" / "secrets_scan.py"
    assert packaged.is_file()
    assert packaged.read_bytes() == _source_bytes("scripts/secrets_scan.py")


def test_snapshot_within_limits(paths: Paths) -> None:
    snap = store.snapshot(PKG_DIR, paths)
    assert snap.file_count <= 500
    assert snap.total_bytes <= 25 * 1024 * 1024
    assert snap.path.is_dir()


def test_scan_emits_script_findings(paths: Paths) -> None:
    snap = store.snapshot(PKG_DIR, paths)
    result = security.scan_directory(snap.path)  # read-only, never executes
    assert result.findings, "expected security findings in a 21-script skill"
    assert result.files_scanned >= 1
    rule_ids = {finding.rule_id for finding in result.findings}
    assert "SEC-SCR-001" in rule_ids  # scripts present, not executed


def test_excluded_content_absent() -> None:
    assert not (PKG_DIR / "assets" / "config.json").exists()
    for name in ("adapters", "docs", "tests", ".git"):
        assert not (PKG_DIR / name).exists(), f"{name}/ must not be packaged"
