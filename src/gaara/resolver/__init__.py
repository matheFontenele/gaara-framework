"""Effective-profile resolution (docs/SPEC.md §8, docs/ARCHITECTURE.md §2/§5).

Layers, in order: package ``default`` → active global profile → trusted project
``.gaara/`` → explicit CLI overrides. Non-security state (toggles, assignments)
is unioned so a project can only *add* scope; security policy is monotonic, so a
project can only *harden* it (docs/SPEC.md §8.3).

Reference and dependency problems are reported as diagnostics, never raised here:
the CLI decides the exit code from its own validation pass.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from gaara import discovery, profiles, registry, trust
from gaara.models import Kind, Policy
from gaara.paths import Paths
from gaara.profiles import Profile, ProfileError


class ResolveError(Exception):
    """Unrecoverable resolution failure. ``code`` is stable for tests/exit codes."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(slots=True)
class Diagnostic:
    code: str
    message: str
    subject: str | None = None


@dataclass(slots=True)
class EffectiveProfile:
    name: str
    host: str
    agents: dict[str, bool]
    skills: dict[str, bool]
    assignments: dict[str, list[str]]
    policy: Policy
    models: dict[str, str] = field(default_factory=dict)
    layers: list[str] = field(default_factory=list)
    diagnostics: list[Diagnostic] = field(default_factory=list)


@dataclass(slots=True)
class KnownComponent:
    id: str
    kind: str
    tags: tuple[str, ...] = ()
    accepted_skill_tags: tuple[str, ...] = ()
    installed: bool = False
    source_path: str | None = None
    required_skills: tuple[str, ...] = ()
    delegates_to: tuple[str, ...] = ()


@dataclass(slots=True)
class SkillSuggestion:
    id: str
    tags_matched: list[str]


def _manifest_relations(
    candidate: discovery.Candidate,
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Return ``(accepted_skill_tags, required_skills, delegates_to)`` for an agent."""
    manifest = candidate.meta.manifest
    if candidate.kind is not Kind.agent or manifest is None:
        return (), (), ()
    accepted = tuple(getattr(manifest, "accepted_skill_tags", ()) or ())
    required = tuple(getattr(manifest, "required_skills", ()) or ())
    routing = getattr(manifest, "routing", None)
    delegates = tuple(routing.delegates_to) if routing is not None else ()
    return accepted, required, delegates


def known_components(paths: Paths, project_root: Path | None = None) -> dict[str, KnownComponent]:
    """Merge discovered candidates with registry records, keyed by id (sorted)."""
    result: dict[str, KnownComponent] = {}

    for candidate in discovery.discover(paths, project_root).candidates:
        accepted, required, delegates = _manifest_relations(candidate)
        result[candidate.id] = KnownComponent(
            id=candidate.id,
            kind=candidate.kind.value,
            tags=tuple(candidate.meta.tags),
            accepted_skill_tags=accepted,
            required_skills=required,
            delegates_to=delegates,
            installed=False,
            source_path=str(candidate.source_path),
        )

    for record in registry.list_components(paths):
        existing = result.get(record.id)
        # Registry wins for state; discovery keeps providing manifest-derived info.
        tags = tuple(record.tags) if record.tags else (existing.tags if existing else ())
        result[record.id] = KnownComponent(
            id=record.id,
            kind=record.kind,
            tags=tags,
            accepted_skill_tags=existing.accepted_skill_tags if existing else (),
            required_skills=existing.required_skills if existing else (),
            delegates_to=existing.delegates_to if existing else (),
            installed=record.digest is not None,
            source_path=record.source_path or (existing.source_path if existing else None),
        )

    return {key: result[key] for key in sorted(result)}


def _merge_toggles(
    existing: dict[str, bool],
    incoming: dict[str, bool],
    diagnostics: list[Diagnostic],
) -> None:
    """Union toggles in place: enabled = existing OR incoming (project can only add)."""
    for component_id, enabled in incoming.items():
        if not enabled and existing.get(component_id, False):
            diagnostics.append(
                Diagnostic(
                    "project_disable_ignored",
                    f"project tried to disable {component_id}, already enabled globally; "
                    "keeping it enabled",
                    component_id,
                )
            )
            continue
        existing[component_id] = existing.get(component_id, False) or enabled


def _merge_assignments(existing: dict[str, list[str]], incoming: dict[str, list[str]]) -> None:
    """Union per-agent skill lists, preserving order and de-duplicating."""
    for agent_id, skills in incoming.items():
        target = existing.setdefault(agent_id, [])
        for skill_id in skills:
            if skill_id not in target:
                target.append(skill_id)


def _apply_policy(policy: Policy, override: Policy, diagnostics: list[Diagnostic]) -> Policy:
    merged, relaxations = Policy.merge(policy, override)
    diagnostics.extend(Diagnostic("policy_relaxation_attempt", message) for message in relaxations)
    return merged


def resolve(
    paths: Paths,
    *,
    profile: str = "default",
    project_root: Path | None = None,
    overrides: dict | None = None,
) -> EffectiveProfile:
    """Resolve the effective profile across all layers (docs/SPEC.md §8.2)."""
    diagnostics: list[Diagnostic] = []
    layers: list[str] = ["default"]

    # --- global layer ------------------------------------------------------
    try:
        global_profile = profiles.load_global(paths, profile)
    except ProfileError as error:
        if error.code == "profile_not_found" and profile == profiles.DEFAULT_PROFILE_NAME:
            global_profile = profiles.default_profile()
        elif error.code == "profile_not_found":
            raise ResolveError("profile_not_found", f"profile not found: {profile!r}") from error
        else:
            raise ResolveError(error.code, str(error)) from error
    layers.append(f"global:{profile}")

    # --- project layer (only if present and trusted) -----------------------
    project_profile: Profile | None = None
    if project_root is not None:
        root = Path(project_root).expanduser()
        profile_file = root / ".gaara" / "profile.yaml"
        if profile_file.exists():
            if not trust.is_trusted(paths, root):
                diagnostics.append(
                    Diagnostic(
                        "project_profile_untrusted",
                        f"project {root} is not trusted; .gaara/profile.yaml ignored",
                        str(profile_file),
                    )
                )
            else:
                try:
                    project_profile = profiles.load_project(root)
                except ProfileError as error:
                    diagnostics.append(Diagnostic(error.code, str(error), str(profile_file)))
                if project_profile is not None:
                    layers.append("project")

    # --- merge non-security state -----------------------------------------
    host = global_profile.host
    if project_profile is not None:
        host = project_profile.host

    agents = dict(global_profile.agents)
    skills = dict(global_profile.skills)
    assignments = {key: list(value) for key, value in global_profile.assignments.items()}

    if project_profile is not None:
        _merge_toggles(agents, project_profile.agents, diagnostics)
        _merge_toggles(skills, project_profile.skills, diagnostics)
        _merge_assignments(assignments, project_profile.assignments)

    # Models are a preference, not security: a trusted project may override any key.
    models = dict(global_profile.models)
    if project_profile is not None:
        models.update(project_profile.models)

    # --- merge policy (monotonic) -----------------------------------------
    policy = _apply_policy(Policy(), global_profile.policy, diagnostics)
    if project_profile is not None:
        policy = _apply_policy(policy, project_profile.policy, diagnostics)

    # --- CLI overrides (last layer) ---------------------------------------
    if overrides is not None:
        layers.append("cli")
        for component_id, enabled in (overrides.get("agents") or {}).items():
            agents[component_id] = bool(enabled)
        for component_id, enabled in (overrides.get("skills") or {}).items():
            skills[component_id] = bool(enabled)
        override_policy = overrides.get("policy")
        if override_policy is not None:
            policy = _apply_policy(policy, override_policy, diagnostics)

    # --- reference validation (diagnostics only; never raises) ------------
    known = known_components(paths, project_root)
    referenced: set[str] = set(agents) | set(skills) | set(assignments)
    for skill_ids in assignments.values():
        referenced.update(skill_ids)
    for component_id in sorted(referenced):
        if component_id not in known:
            diagnostics.append(
                Diagnostic(
                    "reference_missing",
                    f"unknown component {component_id}",
                    component_id,
                )
            )

    return EffectiveProfile(
        name=profile,
        host=host,
        agents=agents,
        skills=skills,
        assignments=assignments,
        policy=policy,
        models=models,
        layers=layers,
        diagnostics=diagnostics,
    )


def assigned_skills(effective: EffectiveProfile, agent_id: str) -> list[str]:
    """Sorted unique skills assigned to ``agent_id``."""
    return sorted(set(effective.assignments.get(agent_id, [])))


def candidate_skills(
    paths: Paths,
    effective: EffectiveProfile,
    agent_id: str,
    project_root: Path | None = None,
) -> list[SkillSuggestion]:
    """Tag-intersection suggestions for an agent (docs/SPEC.md §7).

    Suggestion only: never auto-applied. Assigned skills are excluded.
    """
    known = known_components(paths, project_root)
    agent = known.get(agent_id)
    if agent is None or agent.kind != Kind.agent.value:
        return []

    assigned = set(assigned_skills(effective, agent_id))
    accepted = set(agent.accepted_skill_tags)
    suggestions: list[SkillSuggestion] = []
    for component_id, component in known.items():
        if component.kind != Kind.skill.value or component_id in assigned:
            continue
        matched = sorted(accepted & set(component.tags))
        if matched:
            suggestions.append(SkillSuggestion(component_id, matched))
    suggestions.sort(key=lambda suggestion: suggestion.id)
    return suggestions


def check_dependencies(
    effective: EffectiveProfile, known: dict[str, KnownComponent]
) -> list[Diagnostic]:
    """Report unsatisfied ``required_skills``/``routing.delegates_to`` of enabled agents."""
    diagnostics: list[Diagnostic] = []
    for agent_id, enabled in effective.agents.items():
        if not enabled:
            continue
        agent = known.get(agent_id)
        if agent is None or agent.kind != Kind.agent.value:
            continue

        for skill_id in agent.required_skills:
            skill = known.get(skill_id)
            if (
                skill is None
                or skill.kind != Kind.skill.value
                or not effective.skills.get(skill_id, False)
            ):
                diagnostics.append(
                    Diagnostic(
                        "dependency_missing",
                        f"{agent_id} requires skill {skill_id}, which is not enabled",
                        skill_id,
                    )
                )

        for delegate_id in agent.delegates_to:
            target = known.get(delegate_id)
            if target is None or target.kind != Kind.agent.value:
                diagnostics.append(
                    Diagnostic(
                        "delegates_to_missing",
                        f"{agent_id} delegates to {delegate_id}, which is unknown",
                        delegate_id,
                    )
                )
            elif not effective.agents.get(delegate_id, False):
                diagnostics.append(
                    Diagnostic(
                        "delegates_to_disabled",
                        f"{agent_id} delegates to {delegate_id}, which is not enabled",
                        delegate_id,
                    )
                )
    return diagnostics
