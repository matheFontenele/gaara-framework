"""Effective-profile resolution and dependencies (docs/SPEC.md §7–§8)."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import write_agent, write_skill

from gaara import registry, resolver, trust
from gaara.models import Policy
from gaara.paths import Paths
from gaara.resolver import (
    EffectiveProfile,
    ResolveError,
    SkillSuggestion,
)


def _write_profile(
    paths: Paths,
    name: str = "default",
    *,
    agents: dict[str, bool] | None = None,
    skills: dict[str, bool] | None = None,
    assignments: dict[str, list[str]] | None = None,
    models: dict[str, str] | None = None,
    policy: str | None = None,
) -> None:
    lines = ["schema_version: 1", "profile:", f"  name: {name}", "  host: opencode"]
    if policy is not None:
        lines.append("policy:")
        lines.append(policy)
    if agents:
        lines.append("agents:")
        lines += [f"  {cid}: {{enabled: {str(v).lower()}}}" for cid, v in agents.items()]
    if skills:
        lines.append("skills:")
        lines += [f"  {cid}: {{enabled: {str(v).lower()}}}" for cid, v in skills.items()]
    if assignments:
        lines.append("assignments:")
        for cid, values in assignments.items():
            lines.append(f"  {cid}:")
            lines.append(f"    skills: [{', '.join(values)}]")
    if models:
        lines.append("models:")
        lines += [f"  {cid}: {model}" for cid, model in models.items()]
    directory = paths.config / "profiles"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _agent(
    paths: Paths,
    slug: str,
    *,
    accepted: str = "[coding]",
    required: list[str] | None = None,
    delegates: list[str] | None = None,
) -> Path:
    lines = [
        "schema_version: 1",
        f"name: Agente {slug}",
        "description: Agente de teste",
        "prompt: PROMPT.md",
        "tags: [implementation]",
        f"accepted_skill_tags: {accepted}",
    ]
    if required:
        lines.append(f"required_skills: [{', '.join(required)}]")
    if delegates:
        lines.append("routing:")
        lines.append(f"  delegates_to: [{', '.join(delegates)}]")
    return write_agent(paths.agents_dir / slug, agent_yaml="\n".join(lines) + "\n")


def _skill(paths: Paths, slug: str, *, tags: str = "[coding]") -> Path:
    directory = write_skill(paths.skills_dir / slug)
    (directory / "skill.yaml").write_text(
        f"schema_version: 1\nname: {slug}\ndescription: skill de teste\ntags: {tags}\n",
        encoding="utf-8",
    )
    return directory


def _project(tmp_path: Path, body: str) -> Path:
    project = tmp_path / "projeto"
    gaara = project / ".gaara"
    gaara.mkdir(parents=True)
    (gaara / "profile.yaml").write_text(body, encoding="utf-8")
    return project


def test_resolve_default_without_global_profile(paths: Paths) -> None:
    effective = resolver.resolve(paths)
    assert effective.name == "default"
    assert effective.host == "opencode"
    assert effective.layers == ["default", "global:default"]
    assert effective.agents == {}
    assert effective.skills == {}
    assert effective.policy == Policy()
    assert effective.diagnostics == []


def test_resolve_unknown_profile_raises(paths: Paths) -> None:
    with pytest.raises(ResolveError) as caught:
        resolver.resolve(paths, profile="ghost")
    assert caught.value.code == "profile_not_found"


def test_resolve_unions_global_and_project_enables(paths: Paths, tmp_path: Path) -> None:
    _skill(paths, "skill-a")
    _skill(paths, "skill-b")
    _write_profile(paths, skills={"local/skill-a": True})
    project = _project(
        tmp_path,
        "schema_version: 1\nprofile:\n  name: default\nskills:\n  local/skill-b: {enabled: true}\n",
    )
    trust.trust(paths, project)

    effective = resolver.resolve(paths, project_root=project)

    assert effective.skills == {"local/skill-a": True, "local/skill-b": True}
    assert effective.layers == ["default", "global:default", "project"]


def test_project_disable_is_ignored(paths: Paths, tmp_path: Path) -> None:
    _agent(paths, "agent-a")
    _write_profile(paths, agents={"local/agent-a": True})
    project = _project(
        tmp_path,
        "schema_version: 1\n"
        "profile:\n"
        "  name: default\n"
        "agents:\n"
        "  local/agent-a: {enabled: false}\n",
    )
    trust.trust(paths, project)

    effective = resolver.resolve(paths, project_root=project)

    assert effective.agents["local/agent-a"] is True
    diagnostic = next(d for d in effective.diagnostics if d.code == "project_disable_ignored")
    assert diagnostic.subject == "local/agent-a"


def test_untrusted_project_profile_is_ignored(paths: Paths, tmp_path: Path) -> None:
    _skill(paths, "skill-a")
    project = _project(
        tmp_path,
        "schema_version: 1\nprofile:\n  name: default\nskills:\n  local/skill-a: {enabled: true}\n",
    )

    effective = resolver.resolve(paths, project_root=project)

    assert effective.skills == {}
    assert "project" not in effective.layers
    assert any(d.code == "project_profile_untrusted" for d in effective.diagnostics)


def test_resolve_models_are_carried_and_project_overrides(paths: Paths, tmp_path: Path) -> None:
    _agent(paths, "agent-a")
    _agent(paths, "agent-b")
    _write_profile(
        paths,
        models={
            "local/agent-a": "9router/lite-models",
            "local/agent-b": "9router/Alucom",
        },
    )
    project = _project(
        tmp_path,
        "schema_version: 1\nprofile:\n  name: default\nmodels:\n  local/agent-a: openai/gpt-4o\n",
    )
    trust.trust(paths, project)

    effective = resolver.resolve(paths, project_root=project)

    # Project overrides the shared key; the global-only key survives.
    assert effective.models == {
        "local/agent-a": "openai/gpt-4o",
        "local/agent-b": "9router/Alucom",
    }


def test_project_policy_relaxation_is_reported(paths: Paths, tmp_path: Path) -> None:
    project = _project(
        tmp_path,
        "schema_version: 1\nprofile:\n  name: default\npolicy:\n  scanner_enabled: false\n",
    )
    trust.trust(paths, project)

    effective = resolver.resolve(paths, project_root=project)

    assert effective.policy.scanner_enabled is True
    diagnostic = next(d for d in effective.diagnostics if d.code == "policy_relaxation_attempt")
    assert "scanner_enabled=true" in diagnostic.message


def test_reference_missing_is_a_diagnostic(paths: Paths) -> None:
    _write_profile(paths, skills={"local/ghost": True})

    effective = resolver.resolve(paths)

    diagnostic = next(d for d in effective.diagnostics if d.code == "reference_missing")
    assert diagnostic.subject == "local/ghost"


def test_dependency_and_delegation_diagnostics(paths: Paths) -> None:
    _agent(paths, "agent-a", required=["local/dep-skill"], delegates=["local/other-agent"])
    _skill(paths, "dep-skill")
    _agent(paths, "other-agent")
    _write_profile(paths, agents={"local/agent-a": True})

    effective = resolver.resolve(paths)
    known = resolver.known_components(paths)
    diagnostics = resolver.check_dependencies(effective, known)

    assert any(
        d.code == "dependency_missing" and d.subject == "local/dep-skill" for d in diagnostics
    )
    assert any(
        d.code == "delegates_to_missing" and d.subject == "local/other-agent" for d in diagnostics
    )

    _write_profile(
        paths,
        agents={"local/agent-a": True, "local/other-agent": True},
        skills={"local/dep-skill": True},
    )
    satisfied = resolver.resolve(paths)
    assert resolver.check_dependencies(satisfied, resolver.known_components(paths)) == []


def test_candidate_skills_intersection_and_exclusion(paths: Paths) -> None:
    _agent(paths, "agent-a", accepted="[coding, testing]")
    _skill(paths, "skill-a", tags="[coding, security]")
    _skill(paths, "skill-b", tags="[security]")
    _skill(paths, "skill-c", tags="[testing]")

    effective = EffectiveProfile(
        name="default",
        host="opencode",
        agents={"local/agent-a": True},
        skills={},
        assignments={"local/agent-a": ["local/skill-c"]},
        policy=Policy(),
    )

    suggestions = resolver.candidate_skills(paths, effective, "local/agent-a")

    assert suggestions == [SkillSuggestion("local/skill-a", ["coding"])]


def test_candidate_skills_empty_for_unknown_or_skill(paths: Paths) -> None:
    _skill(paths, "skill-a")
    effective = EffectiveProfile(
        name="default",
        host="opencode",
        agents={},
        skills={},
        assignments={},
        policy=Policy(),
    )
    assert resolver.candidate_skills(paths, effective, "local/skill-a") == []
    assert resolver.candidate_skills(paths, effective, "local/missing") == []


def test_assigned_skills_sorted_unique() -> None:
    effective = EffectiveProfile(
        name="default",
        host="opencode",
        agents={},
        skills={},
        assignments={"local/agent-a": ["local/b", "local/a", "local/b"]},
        policy=Policy(),
    )
    assert resolver.assigned_skills(effective, "local/agent-a") == ["local/a", "local/b"]
    assert resolver.assigned_skills(effective, "local/other") == []


def test_cli_overrides_are_last_layer(paths: Paths) -> None:
    _agent(paths, "agent-a")
    _write_profile(paths, policy="  strict: false\n")

    effective = resolver.resolve(
        paths,
        overrides={"agents": {"local/agent-a": True}, "policy": Policy(strict=True)},
    )

    assert effective.layers == ["default", "global:default", "cli"]
    assert effective.agents["local/agent-a"] is True
    assert effective.policy.strict is True


def test_known_components_merges_registry_state(paths: Paths) -> None:
    _skill(paths, "skill-a", tags="[coding, security]")
    _agent(paths, "agent-a", accepted="[coding]", required=["local/skill-a"])

    known = resolver.known_components(paths)
    assert set(known) == {"local/agent-a", "local/skill-a"}
    assert known["local/skill-a"].tags == ("coding", "security")
    assert known["local/agent-a"].accepted_skill_tags == ("coding",)
    assert known["local/agent-a"].required_skills == ("local/skill-a",)
    assert known["local/skill-a"].enabled is False
    assert known["local/skill-a"].installed is False

    record = registry.from_candidate(discovery_candidate(paths, "local/skill-a"))
    record.digest = "sha256:" + "0" * 64
    record.enabled = True
    registry.save(paths, record)

    refreshed = resolver.known_components(paths)
    assert refreshed["local/skill-a"].enabled is True
    assert refreshed["local/skill-a"].installed is True


def discovery_candidate(paths: Paths, component_id: str):
    from gaara import discovery

    candidate = discovery.discover(paths).get(component_id)
    assert candidate is not None
    return candidate
