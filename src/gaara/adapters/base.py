"""Host-adapter contract types (docs/ARCHITECTURE.md §2).

The adapter is a pure translator: the Core resolves the effective profile and hands it
a :class:`DesiredState`; the adapter turns that into concrete host files. Nothing here
knows about OpenCode paths — that lives in ``gaara.adapters.opencode``.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class DesiredSkill:
    component_id: str
    host_id: str
    digest: str


@dataclass(frozen=True, slots=True)
class DesiredAgent:
    component_id: str
    host_id: str
    digest: str
    description: str
    mode: str
    prompt_path: str
    allowed_skill_host_ids: tuple[str, ...] = ()
    model: str | None = None
    # Declared ``agent.yaml`` permissions, ``{action: effect}`` with ``Effect.value``
    # strings. The adapter maps each action to host ``permissions`` rules; ``network``
    # fans out to ``webfetch``+``websearch`` (docs/SPEC.md §6.1, OPENCODE_SPIKE §4.2).
    permissions: dict[str, str] = field(default_factory=dict)
    # Declared ``agent.yaml`` capabilities (``Capability.value`` strings). Used to derive
    # ``edit`` when no ``write`` permission is declared: ``write`` present → allow, absent
    # → deny, so an undeclared capability never falls back to the host's implicit allow.
    capabilities: tuple[str, ...] = ()
    # Declared delegation scope (``routing.delegates_to`` ∩ enabled ∩ materialized).
    # ``None`` = agent declares no delegation scope (host default, current behavior);
    # a tuple (possibly empty) = declared scope, emitted as ``subagent: "*" deny`` then
    # one ``allow`` per host id (last matching rule wins).
    subagent_allowlist: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class DesiredState:
    profile: str = "default"
    skills: tuple[DesiredSkill, ...] = ()
    agents: tuple[DesiredAgent, ...] = ()


@dataclass(frozen=True, slots=True)
class PlannedOp:
    action: str
    kind: str
    component_id: str
    host_id: str
    path: str
    reason: str = ""


@dataclass(frozen=True, slots=True)
class Plan:
    ops: tuple[PlannedOp, ...]

    @property
    def has_changes(self) -> bool:
        return any(op.action != "noop" for op in self.ops)

    def by_action(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for op in self.ops:
            counts[op.action] = counts.get(op.action, 0) + 1
        return counts


@dataclass(frozen=True, slots=True)
class Drift:
    component_id: str
    kind: str
    path: str
    state: str  # ok | missing | modified | orphan | unmanaged
