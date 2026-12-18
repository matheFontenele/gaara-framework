"""Integration: the findings table stays quiet when a baseline suppresses everything (Lote B).

When a versioned baseline (D5) pins the whole finding set (NEW = 0) the audit output
must show only the ``baseline: N known, 0 new`` line — the table of known findings is
noise. ``--verbose`` restores it; a synthetic NEW finding is never hidden.
"""

from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path

from typer.testing import CliRunner

from gaara import manifest, registry, security
from gaara.cli import app
from gaara.models import Kind
from gaara.security import baseline
from gaara.store import revalidate

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGES = REPO_ROOT / "packages"

runner = CliRunner()


def test_audit_quiet_when_baseline_suppresses_all(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init", "--starter"]).exit_code == 0

    audited = runner.invoke(app, ["audit", "builtin/g-security"])
    assert audited.exit_code == 0, audited.stdout
    assert "baseline: 182 known, 0 new" in audited.stdout
    assert "Findings" not in audited.stdout
    assert "SEC-FS-001" not in audited.stdout


def test_audit_verbose_shows_all_findings(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))
    assert runner.invoke(app, ["init", "--starter"]).exit_code == 0

    audited = runner.invoke(app, ["audit", "builtin/g-security", "--verbose"])
    assert audited.exit_code == 0, audited.stdout
    assert "baseline: 182 known, 0 new" in audited.stdout
    assert "Findings" in audited.stdout
    assert "SEC-FS-001" in audited.stdout


def test_init_starter_enable_path_is_quiet(paths, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(PACKAGES))

    result = runner.invoke(app, ["init", "--starter"])
    assert result.exit_code == 0, result.stdout
    assert "baseline: 182 known, 0 new" in result.stdout
    # Every starter component is baselined; none leaves a NEW finding → no table.
    assert "Findings" not in result.stdout
    assert "SEC-FS-001" not in result.stdout


def test_new_finding_still_printed(paths, monkeypatch) -> None:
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

    audited = runner.invoke(app, ["audit", "builtin/g-security"])
    assert audited.exit_code == 0, audited.stdout

    assert "baseline: 181 known, 1 new" in audited.stdout
    assert "Findings" in audited.stdout
    assert unique_high[0] in audited.stdout
