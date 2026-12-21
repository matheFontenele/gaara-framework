"""Builtin components: discovery + frozen digest vector (docs/SPEC.md §2.1).

`builtin/*` is discovered only when `GAARA_PACKAGES_HOME` points at the packaged tree
(here, the repo's `packages/`). Each builtin is snapshotted and compared against the
recorded `gaara-tree-v1` digest, so any content drift is caught deterministically.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from gaara import discovery
from gaara.paths import Paths
from gaara.store import snapshot

ROOT = Path(__file__).resolve().parents[2]
PACKAGES = ROOT / "packages"
DIGESTS_PATH = PACKAGES / "builtin-digests.json"

EXPECTED_IDS = {
    "builtin/orchestrator",
    "builtin/explorer",
    "builtin/implementer",
    "builtin/security",
    "builtin/tester",
    "builtin/researcher",
    "builtin/reviewer",
    "builtin/designer",
    "builtin/debugger",
    "builtin/docs-writer",
    "builtin/architect",
    "builtin/git-manager",
    "builtin/g-orchestrator",
    "builtin/g-explorer",
    "builtin/g-implementer",
    "builtin/g-security",
    "builtin/g-tester",
    "builtin/g-researcher",
    "builtin/g-reviewer",
    "builtin/g-designer",
    "builtin/g-debugger",
    "builtin/g-docs-writer",
    "builtin/g-architect",
    "builtin/g-git-manager",
}


def _discovered(paths: Paths, monkeypatch) -> dict[str, Path]:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    result = discovery.discover(paths)
    return {candidate.id: candidate.source_path for candidate in result.candidates}


def test_all_starter_builtins_are_discovered(paths: Paths, monkeypatch) -> None:
    found = _discovered(paths, monkeypatch)
    assert set(found) >= EXPECTED_IDS, f"missing builtins: {EXPECTED_IDS - set(found)}"
    for component_id in EXPECTED_IDS:
        assert component_id in found


@pytest.mark.skipif(
    sys.platform == "win32", reason="executable bit is POSIX-only; frozen vector computed on POSIX"
)
def test_builtin_digests_match_recorded_vector(paths: Paths, monkeypatch) -> None:
    recorded = json.loads(DIGESTS_PATH.read_text(encoding="utf-8"))
    assert set(recorded) == EXPECTED_IDS, "builtin-digests.json must cover exactly the starter set"
    found = _discovered(paths, monkeypatch)
    mismatches: list[str] = []
    for component_id, expected in sorted(recorded.items()):
        digest = snapshot(found[component_id], paths).digest
        if digest != expected:
            mismatches.append(f"{component_id}: {digest} != {expected}")
    assert not mismatches, "builtin content drifted:\n" + "\n".join(mismatches)
