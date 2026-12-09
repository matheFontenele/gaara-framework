"""Approximate per-agent/profile context cost (docs/SPEC.md §11, PLANO §11).

No host/model tokenizer is wired in, so every figure is a *size-based estimate*:
``approx_tokens = entrypoint_bytes // 4``. Results are always flagged approximate and
must never be presented as an exact token count. Only the component entrypoint is
read (``PROMPT.md`` for agents, ``SKILL.md`` for skills); nothing else is walked, so
ignored trees such as ``.git/`` are never touched.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from gaara import manifest, registry, resolver, store
from gaara.paths import Paths
from gaara.resolver import EffectiveProfile, KnownComponent

BYTES_PER_TOKEN = 4
TOP_CONTRIBUTORS = 5


@dataclass(slots=True)
class ComponentEstimate:
    id: str
    kind: str
    entrypoint_bytes: int
    approx_tokens: int


@dataclass(slots=True)
class AgentContext:
    agent_id: str
    prompt_bytes: int
    approx_prompt_tokens: int
    skills: list[ComponentEstimate]
    total_bytes: int
    approx_total_tokens: int


@dataclass(slots=True)
class ProfileContext:
    profile: str
    agents: list[AgentContext]
    total_bytes: int
    approx_total_tokens: int
    top_contributors: list[tuple[str, int]]
    approximate: bool = True


def _slug(component_id: str) -> str:
    _, _, slug = component_id.partition("/")
    return slug or component_id


def _resolve_dir(paths: Paths, component: KnownComponent) -> Path | None:
    """Prefer the installed store snapshot, else the discovered source path."""
    record = registry.load(paths, component.id)
    if record is not None and record.digest:
        snapshot = store.store_path(paths, record.digest)
        if snapshot.is_dir():
            return snapshot
    if component.source_path:
        source = Path(component.source_path)
        if source.is_dir() and not source.is_symlink():
            return source
    return None


def _entrypoint_name(directory: Path, component: KnownComponent) -> str:
    default = "PROMPT.md" if component.kind == "agent" else "SKILL.md"
    try:
        if component.kind == "agent":
            meta = manifest.load_agent(directory, slug=_slug(component.id))
        else:
            meta = manifest.load_skill(directory, slug=_slug(component.id))
    except manifest.ManifestError:
        return default
    return meta.entrypoint


def _entrypoint_bytes(paths: Paths, component: KnownComponent) -> int:
    directory = _resolve_dir(paths, component)
    if directory is None:
        return 0
    target = directory / _entrypoint_name(directory, component)
    try:
        if target.is_symlink() or not target.is_file():
            return 0
        return target.stat().st_size
    except OSError:
        return 0


def estimate(
    paths: Paths,
    effective: EffectiveProfile,
    project_root: Path | None = None,
) -> ProfileContext:
    """Estimate context cost from effective toggles/assignments (deterministic)."""
    known = resolver.known_components(paths, project_root)
    agents: list[AgentContext] = []
    contributors: list[tuple[str, int]] = []

    for agent_id in sorted(effective.agents):
        if not effective.agents.get(agent_id):
            continue
        agent = known.get(agent_id)
        if agent is None or agent.kind != "agent":
            continue

        prompt_bytes = _entrypoint_bytes(paths, agent)
        skills: list[ComponentEstimate] = []
        for skill_id in resolver.assigned_skills(effective, agent_id):
            if not effective.skills.get(skill_id, False):
                continue
            skill = known.get(skill_id)
            if skill is None or skill.kind != "skill":
                continue
            size = _entrypoint_bytes(paths, skill)
            skills.append(
                ComponentEstimate(
                    id=skill_id,
                    kind="skill",
                    entrypoint_bytes=size,
                    approx_tokens=size // BYTES_PER_TOKEN,
                )
            )
            contributors.append((skill_id, size))

        skills.sort(key=lambda estimate_: estimate_.id)
        total_bytes = prompt_bytes + sum(skill.entrypoint_bytes for skill in skills)
        agents.append(
            AgentContext(
                agent_id=agent_id,
                prompt_bytes=prompt_bytes,
                approx_prompt_tokens=prompt_bytes // BYTES_PER_TOKEN,
                skills=skills,
                total_bytes=total_bytes,
                approx_total_tokens=total_bytes // BYTES_PER_TOKEN,
            )
        )
        contributors.append((agent_id, prompt_bytes))

    agents.sort(key=lambda agent: agent.agent_id)
    total_bytes = sum(agent.total_bytes for agent in agents)
    contributors.sort(key=lambda item: (-item[1], item[0]))
    return ProfileContext(
        profile=effective.name,
        agents=agents,
        total_bytes=total_bytes,
        approx_total_tokens=total_bytes // BYTES_PER_TOKEN,
        top_contributors=contributors[:TOP_CONTRIBUTORS],
    )
