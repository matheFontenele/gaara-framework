"""Declarative agent checks: SEC-AGT-001/002/003."""

from __future__ import annotations

from pathlib import Path

from gaara.models import AgentManifest, Capability, Effect, Kind
from gaara.security import scan_component


def _manifest(**overrides) -> AgentManifest:
    data = {"name": "Agent", "description": "Test agent."}
    data.update(overrides)
    return AgentManifest(**data)


def _agent_findings(tmp_path: Path, manifest: AgentManifest):
    return scan_component(tmp_path, kind=Kind.agent, manifest=manifest).findings


def test_broad_capabilities(tmp_path: Path) -> None:
    findings = _agent_findings(
        tmp_path, _manifest(capabilities=[Capability.shell, Capability.network])
    )
    agt1 = [finding for finding in findings if finding.rule_id == "SEC-AGT-001"]
    assert len(agt1) == 1
    assert agt1[0].severity == "medium"
    assert agt1[0].path == "agent.yaml"
    assert agt1[0].line == 1
    assert agt1[0].evidence == "network, shell"


def test_broad_permission_allow(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(permissions={"write": Effect.allow}))
    agt1 = [finding for finding in findings if finding.rule_id == "SEC-AGT-001"]
    assert len(agt1) == 1
    assert agt1[0].evidence == "write"


def test_broad_tool_without_capabilities(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(tools=["bash"]))
    agt1 = [finding for finding in findings if finding.rule_id == "SEC-AGT-001"]
    assert len(agt1) == 1
    assert "shell" in agt1[0].evidence
    assert "bash" in agt1[0].evidence


def test_write_tool_is_wide(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(tools=["write"]))
    agt1 = [finding for finding in findings if finding.rule_id == "SEC-AGT-001"]
    assert len(agt1) == 1
    assert "write" in agt1[0].evidence


def test_divergent_capability(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(capabilities=[Capability.read]))
    agt2 = [finding for finding in findings if finding.rule_id == "SEC-AGT-002"]
    assert len(agt2) == 1
    assert agt2[0].evidence == "read"


def test_capability_backed_by_tool(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(capabilities=[Capability.read], tools=["cat"]))
    assert all(finding.rule_id != "SEC-AGT-002" for finding in findings)


def test_capability_backed_by_permission(tmp_path: Path) -> None:
    findings = _agent_findings(
        tmp_path,
        _manifest(capabilities=[Capability.read], permissions={"read": Effect.allow}),
    )
    assert all(finding.rule_id != "SEC-AGT-002" for finding in findings)


def test_subagent_allow(tmp_path: Path) -> None:
    findings = _agent_findings(tmp_path, _manifest(permissions={"subagent": Effect.allow}))
    agt3 = [finding for finding in findings if finding.rule_id == "SEC-AGT-003"]
    assert len(agt3) == 1
    assert agt3[0].severity == "low"
    assert agt3[0].evidence == "subagent"


def test_benign_agent_has_no_agent_findings(tmp_path: Path) -> None:
    findings = _agent_findings(
        tmp_path,
        _manifest(
            capabilities=[Capability.read],
            tools=["read", "grep"],
            permissions={"read": Effect.allow},
        ),
    )
    assert all(not finding.rule_id.startswith("SEC-AGT") for finding in findings)


def test_skill_kind_ignores_manifest(tmp_path: Path) -> None:
    manifest = _manifest(capabilities=[Capability.shell])
    findings = scan_component(tmp_path, kind=Kind.skill, manifest=manifest).findings
    assert all(not finding.rule_id.startswith("SEC-AGT") for finding in findings)
