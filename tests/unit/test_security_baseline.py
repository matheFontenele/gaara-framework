"""Unit: versioned baseline load / known_for / split (D5)."""

from __future__ import annotations

import json
from pathlib import Path

from gaara.security import baseline


def _finding(normalized: tuple[str, str, str, str]):
    from gaara.security import Finding

    rule_id, path, severity, digest = normalized
    return Finding(
        rule_id=rule_id,
        severity=severity,
        path=path,
        line=1,
        message="x",
        evidence="x",
        raw_sha256=digest,
    )


def test_load_absent_returns_empty_dict(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("GAARA_PACKAGES_HOME", str(tmp_path))  # dir exists, file does not
    assert baseline.load() == {}
    assert baseline.load(tmp_path / "nope.json") == {}


def test_load_malformed_never_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert baseline.load(bad) == {}
    listed = tmp_path / "list.json"
    listed.write_text("[1, 2, 3]", encoding="utf-8")
    assert baseline.load(listed) == {}


def test_known_for_only_on_exact_digest() -> None:
    data = {
        "components": {
            "builtin/g-security": {
                "digest": "sha256:aaa",
                "findings": [["SEC-FS-001", "references/x.md", "high", "deadbeef"]],
            }
        }
    }
    known = baseline.known_for(data, "builtin/g-security", "sha256:aaa")
    assert known == {("SEC-FS-001", "references/x.md", "high", "deadbeef")}

    # Stale digest, unknown component, and absent baseline all suppress nothing.
    assert baseline.known_for(data, "builtin/g-security", "sha256:bbb") is None
    assert baseline.known_for(data, "builtin/other", "sha256:aaa") is None
    assert baseline.known_for({}, "builtin/g-security", "sha256:aaa") is None


def test_split_separates_known_and_new() -> None:
    known = {("SEC-FS-001", "a.md", "high", "1"), ("SEC-AGT-001", "agent.yaml", "medium", "2")}
    findings = [
        _finding(("SEC-FS-001", "a.md", "high", "1")),
        _finding(("SEC-AGT-001", "agent.yaml", "medium", "2")),
        _finding(("SEC-INJ-001", "b.md", "high", "3")),
    ]
    kept, fresh = baseline.split(findings, known)
    assert [f.normalized for f in kept] == [
        ("SEC-FS-001", "a.md", "high", "1"),
        ("SEC-AGT-001", "agent.yaml", "medium", "2"),
    ]
    assert [f.normalized for f in fresh] == [("SEC-INJ-001", "b.md", "high", "3")]

    # No suppression set → everything is new.
    all_new = baseline.split(findings, None)
    assert all_new == ([], findings)


def test_load_reads_written_file(tmp_path: Path) -> None:
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"schema_version": 1, "components": {}}), encoding="utf-8")
    assert baseline.load(path) == {"schema_version": 1, "components": {}}
