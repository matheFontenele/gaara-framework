"""Approximate context-cost estimation (docs/SPEC.md §11, PLANO §11)."""

from __future__ import annotations

from gaara import context_report
from gaara.context_report import AgentContext, ComponentEstimate, ProfileContext
from gaara.models import Policy
from gaara.paths import Paths
from gaara.resolver import EffectiveProfile
from tests.conftest import write_agent, write_skill

AGENT_PROMPT = "agent instructions body\n"
SKILL_BODY = "skill body\n"


def _effective(**overrides: object) -> EffectiveProfile:
    base: dict[str, object] = {
        "name": "default",
        "host": "opencode",
        "agents": {},
        "skills": {},
        "assignments": {},
        "policy": Policy(),
    }
    base.update(overrides)
    return EffectiveProfile(**base)  # type: ignore[arg-type]


def test_estimate_agent_and_assigned_skill(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / "my-agent",
        agent_yaml="id: local/my-agent\nname: My Agent\ndescription: test agent\n",
        prompt=AGENT_PROMPT,
    )
    write_skill(paths.skills_dir / "my-skill", body=SKILL_BODY)

    effective = _effective(
        agents={"local/my-agent": True},
        skills={"local/my-skill": True},
        assignments={"local/my-agent": ["local/my-skill"]},
    )
    report = context_report.estimate(paths, effective)

    assert isinstance(report, ProfileContext)
    assert report.profile == "default"
    assert report.approximate is True
    assert len(report.agents) == 1

    agent = report.agents[0]
    assert isinstance(agent, AgentContext)
    assert agent.agent_id == "local/my-agent"
    assert agent.prompt_bytes == len(AGENT_PROMPT)
    assert agent.approx_prompt_tokens == agent.prompt_bytes // 4

    assert len(agent.skills) == 1
    skill = agent.skills[0]
    assert isinstance(skill, ComponentEstimate)
    assert skill.id == "local/my-skill"
    assert skill.kind == "skill"
    assert skill.entrypoint_bytes == len(SKILL_BODY)
    assert skill.approx_tokens == skill.entrypoint_bytes // 4

    expected_total = len(AGENT_PROMPT) + len(SKILL_BODY)
    assert agent.total_bytes == expected_total
    assert agent.approx_total_tokens == expected_total // 4
    assert report.total_bytes == expected_total
    assert report.approx_total_tokens == expected_total // 4

    # top_contributors: agent prompt (21B) then skill; ties broken by id ascending.
    assert report.top_contributors == [
        ("local/my-agent", len(AGENT_PROMPT)),
        ("local/my-skill", len(SKILL_BODY)),
    ]


def test_estimate_skips_disabled_and_unassigned(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / "on-agent",
        agent_yaml="name: OnAgent\ndescription: enabled\n",
        prompt="on\n",
    )
    write_agent(
        paths.agents_dir / "off-agent",
        agent_yaml="name: OffAgent\ndescription: disabled\n",
        prompt="off\n",
    )
    write_skill(paths.skills_dir / "enabled-skill", body="e\n")
    write_skill(paths.skills_dir / "disabled-skill", body="d\n")

    effective = _effective(
        agents={"local/off-agent": False, "local/on-agent": True},
        skills={"local/enabled-skill": True, "local/disabled-skill": False},
        assignments={"local/on-agent": ["local/disabled-skill", "local/enabled-skill"]},
    )
    report = context_report.estimate(paths, effective)

    assert [agent.agent_id for agent in report.agents] == ["local/on-agent"]
    agent = report.agents[0]
    # Disabled skill filtered out.
    assert [skill.id for skill in agent.skills] == ["local/enabled-skill"]
    assert agent.total_bytes == len("on\n") + len("e\n")


def test_estimate_agents_sorted_by_id(paths: Paths) -> None:
    for name in ("zeta", "alpha"):
        write_agent(
            paths.agents_dir / name,
            agent_yaml=f"name: {name}\ndescription: {name}\n",
            prompt=f"{name}\n",
        )

    effective = _effective(agents={"local/zeta": True, "local/alpha": True})
    report = context_report.estimate(paths, effective)
    assert [agent.agent_id for agent in report.agents] == ["local/alpha", "local/zeta"]


def test_estimate_top_contributors_ties_and_cap(paths: Paths) -> None:
    big_prompt = "A" * 100 + "\n"
    write_agent(
        paths.agents_dir / "solo",
        agent_yaml="name: Solo\ndescription: agent\n",
        prompt=big_prompt,
    )
    skill_ids = [f"skill-{index}" for index in range(6)]
    for skill_id in skill_ids:
        write_skill(paths.skills_dir / skill_id, body="same-body\n")

    effective = _effective(
        agents={"local/solo": True},
        skills={f"local/{skill_id}": True for skill_id in skill_ids},
        assignments={"local/solo": [f"local/{skill_id}" for skill_id in skill_ids]},
    )
    report = context_report.estimate(paths, effective)

    contributors = report.top_contributors
    assert len(contributors) == 5  # capped at top 5
    # Agent prompt (101B) first; same-size skills follow, ordered by id ascending.
    assert contributors[0] == ("local/solo", len(big_prompt))
    assert [component_id for component_id, _ in contributors[1:]] == [
        "local/skill-0",
        "local/skill-1",
        "local/skill-2",
        "local/skill-3",
    ]


def test_estimate_unknown_agent_is_ignored(paths: Paths) -> None:
    effective = _effective(agents={"local/unknown": True})
    report = context_report.estimate(paths, effective)
    assert report.agents == []
    assert report.total_bytes == 0
    assert report.approx_total_tokens == 0
