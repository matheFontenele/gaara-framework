"""Integration: versioned builtin baseline (D5).

Two guarantees:

- **not stale** — every baseline entry matches the current pack (digest and the exact
  normalized finding set), so a pack/rules change without regeneration fails here.
- **only new alerts** — ``gaara audit builtin/g-security`` reports the whole set as
  known and stays activatable; a synthetic extra finding forces ``approval_required``.
"""

from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from pathlib import Path

import pytest
from typer.testing import CliRunner

from gaara import builtin, manifest, registry, security
from gaara.cli import app
from gaara.models import Kind
from gaara.security import baseline
from gaara.store import revalidate, snapshot

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"
BASELINE_PATH = PACKAGES / "builtin-security-baseline.json"

runner = CliRunner()


def _dirs_by_id() -> dict[str, tuple[Kind, Path]]:
    mapping: dict[str, tuple[Kind, Path]] = {}
    for kind, directories in (
        (Kind.agent, builtin.agent_dirs()),
        (Kind.skill, builtin.skill_dirs()),
    ):
        for directory in directories:
            mapping[f"builtin/{directory.name}"] = (kind, directory)
    return mapping


@pytest.mark.skipif(
    sys.platform == "win32", reason="executable bit is POSIX-only; baseline vector is POSIX"
)
def test_baseline_is_not_stale(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    data = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    components = data["components"]
    assert components, "baseline must cover at least one component"

    mapping = _dirs_by_id()
    assert set(components) <= set(mapping)
    for component_id, entry in components.items():
        kind, directory = mapping[component_id]
        snap = snapshot(directory, paths)
        loader = manifest.load_agent if kind is Kind.agent else manifest.load_skill
        meta = loader(snap.path, slug=directory.name)
        result = security.scan_component(snap.path, kind=kind, manifest=meta.manifest)
        assert snap.digest == entry["digest"], f"{component_id}: pack drifted; regen baseline"
        assert {finding.normalized for finding in result.findings} == {
            tuple(item) for item in entry["findings"]
        }, f"{component_id}: findings drifted; regen baseline"


def test_audit_reports_known_and_stays_activatable(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init", "--starter"]).exit_code == 0

    audited = runner.invoke(app, ["audit", "builtin/g-security", "--json"])
    assert audited.exit_code == 0, audited.stdout
    payload = json.loads(audited.stdout)

    assert payload["baseline"] == {"known": 553, "new": 0}
    assert payload["decision"] == "audited_with_findings"
    assert payload["counts"]["high"] == 112

    record = registry.resolve(paths, "builtin/g-security", None)
    assert record is not None and record.audit_status == "audited_with_findings"


def test_new_finding_forces_approval(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init", "--starter"]).exit_code == 0

    component = registry.resolve(paths, "builtin/g-security", None)
    assert component is not None and component.digest
    root = revalidate(paths, component.digest)
    meta = manifest.load_skill(root, slug="g-security")
    result = security.scan_component(root, kind=Kind.skill, manifest=meta.manifest)

    # Drop exactly one uniquely-occurring high tuple from the pinned set: it becomes new.
    occurrences = Counter(finding.normalized for finding in result.findings)
    unique_high = next(t for t, count in occurrences.items() if count == 1 and t[2] == "high")

    data = copy.deepcopy(baseline.load())
    entry = data["components"]["builtin/g-security"]
    entry["findings"] = [item for item in entry["findings"] if tuple(item) != unique_high]
    monkeypatch.setattr(baseline, "load", lambda path=None: data)

    audited = runner.invoke(app, ["audit", "builtin/g-security", "--json"])
    assert audited.exit_code == 0, audited.stdout
    payload = json.loads(audited.stdout)

    assert payload["baseline"] == {"known": 552, "new": 1}
    assert payload["decision"] == "approval_required"
