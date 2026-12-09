"""Approval carry-forward and reassessment (docs/SPEC.md §8.5)."""

from __future__ import annotations

from gaara.security import Finding, ScanResult, carry_forward, decide, reassess


def _finding(rule_id: str = "SEC-INJ-001", severity: str = "high", evidence: str = "line"):
    return Finding(
        rule_id=rule_id,
        severity=severity,
        path="SKILL.md",
        line=1,
        message="m",
        evidence=evidence,
    )


def _result(*findings: Finding) -> ScanResult:
    return ScanResult(findings=list(findings), files_scanned=1)


def test_same_findings_carry_forward() -> None:
    previous = [_finding().to_dict()]
    assert carry_forward(previous, _result(_finding())) is True


def test_extra_finding_blocks_carry() -> None:
    previous = [_finding().to_dict()]
    new = _result(_finding(), _finding(rule_id="SEC-FS-001"))
    assert carry_forward(previous, new) is False


def test_raised_severity_blocks_carry() -> None:
    previous = [_finding(severity="medium").to_dict()]
    assert carry_forward(previous, _result(_finding(severity="high"))) is False


def test_changed_evidence_blocks_carry() -> None:
    previous = [_finding(evidence="original").to_dict()]
    assert carry_forward(previous, _result(_finding(evidence="tampered"))) is False


def test_empty_previous_never_carries_new_finding() -> None:
    assert carry_forward([], _result(_finding())) is False


def test_reassess_none_uses_decide() -> None:
    result = _result(_finding())
    assert reassess(None, result) == decide(result.findings)


def test_reassess_returns_carried_forward() -> None:
    result = _result(_finding())
    previous = {
        "audit_status": "approved_by_user",
        "findings": [_finding().to_dict()],
        "findings_digest": "sha256:old",
    }
    assert reassess(previous, result) == "approval_carried_forward"


def test_reassess_new_finding_redecides() -> None:
    new = _result(_finding(), _finding(rule_id="SEC-FS-001"))
    previous = {
        "audit_status": "approved_by_user",
        "findings": [_finding().to_dict()],
        "findings_digest": "sha256:old",
    }
    assert reassess(previous, new) == decide(new.findings)


def test_reassess_only_carries_approved_states() -> None:
    result = _result(_finding())
    for status in ("audited_with_findings", "blocked", "not_audited", "audited_no_findings"):
        previous = {
            "audit_status": status,
            "findings": [_finding().to_dict()],
            "findings_digest": "sha256:old",
        }
        assert reassess(previous, result) == decide(result.findings), status


def test_reassess_empty_rescan_is_not_carried_forward() -> None:
    empty = ScanResult(findings=[], files_scanned=1)
    previous = {
        "audit_status": "audited_no_findings",
        "findings": [],
        "findings_digest": "sha256:empty",
    }
    assert reassess(previous, empty) == "audited_no_findings"
