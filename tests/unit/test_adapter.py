"""Unit tests for the OpenCode adapter (docs/ROADMAP.md Fase 5).

Exercises the frozen ``gaara.adapters.opencode`` API directly against real store
snapshots: id mapping (incl. the skill collision fallback), plan actions, apply
idempotency, uninstall (remove vs preserve) and inspect drift states.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import pytest

from gaara.adapters import opencode
from gaara.adapters.base import DesiredAgent, DesiredSkill, DesiredState, Plan, PlannedOp
from gaara.paths import Paths
from gaara.store import snapshot


def _snapshot_skill(paths: Paths, tmp_path: Path, name: str, body: str = "# Skill\n") -> str:
    root = tmp_path / name
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text(body, encoding="utf-8")
    return snapshot(root, paths).digest


def _snapshot_agent(paths: Paths, tmp_path: Path, name: str, prompt: str = "# Agent\n") -> str:
    root = tmp_path / name
    root.mkdir(parents=True)
    (root / "PROMPT.md").write_text(prompt, encoding="utf-8")
    return snapshot(root, paths).digest


def _skill(digest: str, slug: str = "minha") -> DesiredSkill:
    return DesiredSkill(
        component_id=f"local/{slug}",
        host_id=opencode.host_id_for(f"local/{slug}", "skill"),
        digest=digest,
    )


def _agent(digest: str, slug: str = "meu") -> DesiredAgent:
    return DesiredAgent(
        component_id=f"local/{slug}",
        host_id=opencode.host_id_for(f"local/{slug}", "agent"),
        digest=digest,
        description="Agente de teste",
        mode="subagent",
        prompt_path="PROMPT.md",
    )


# --- id mapping -------------------------------------------------------------


def test_host_id_mapping_table() -> None:
    assert opencode.host_id_for("builtin/orchestrator", "agent") == "gaara-orchestrator"
    assert opencode.host_id_for("local/meu-agente", "agent") == "gaara-local-meu-agente"
    assert opencode.host_id_for("builtin/g-security", "skill") == "g-security"
    assert opencode.host_id_for("local/minha-skill", "skill") == "minha-skill"


def test_local_skill_collision_falls_back(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    occupied = opencode.opencode_config_dir() / "skills" / "minha"
    occupied.mkdir(parents=True)
    (occupied / "SKILL.md").write_text("user content\n", encoding="utf-8")

    plan = opencode.plan(paths, DesiredState(skills=(_skill(digest),)))
    op = plan.ops[0]
    assert op.host_id == "gaara-local-minha"
    assert op.action == "create"


def test_builtin_skill_collision_is_conflict(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    occupied = opencode.opencode_config_dir() / "skills" / "foo"
    occupied.mkdir(parents=True)
    (occupied / "SKILL.md").write_text("user content\n", encoding="utf-8")

    skill = DesiredSkill(component_id="builtin/foo", host_id="foo", digest=digest)
    plan = opencode.plan(paths, DesiredState(skills=(skill,)))
    assert plan.ops[0].action == "conflict"


# --- plan actions -----------------------------------------------------------


def test_plan_create_then_noop_then_update(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    desired = DesiredState(skills=(_skill(digest),))

    first = opencode.plan(paths, desired)
    assert [op.action for op in first.ops] == ["create"]
    assert first.has_changes
    assert first.by_action() == {"create": 1}

    opencode.apply(paths, first, desired)
    second = opencode.plan(paths, desired)
    assert [op.action for op in second.ops] == ["noop"]
    assert not second.has_changes

    new_digest = _snapshot_skill(paths, tmp_path, "src2", body="# Skill v2\n")
    third = opencode.plan(paths, DesiredState(skills=(_skill(new_digest),)))
    assert [op.action for op in third.ops] == ["update"]


def test_plan_agent_conflict_on_unmanaged(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "src")
    occupied = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"
    occupied.parent.mkdir(parents=True, exist_ok=True)
    occupied.write_text("foreign\n", encoding="utf-8")

    plan = opencode.plan(paths, DesiredState(agents=(_agent(digest),)))
    assert plan.ops[0].action == "conflict"
    assert plan.ops[0].reason == "unmanaged target"


def test_apply_reports_conflict_signal(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "src")
    occupied = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"
    occupied.parent.mkdir(parents=True, exist_ok=True)
    occupied.write_text("foreign\n", encoding="utf-8")

    desired = DesiredState(agents=(_agent(digest),))
    plan = opencode.plan(paths, desired)
    with pytest.raises(opencode.AdapterError) as caught:
        opencode.apply(paths, plan, desired)
    assert caught.value.code == "unmanaged_target"
    assert occupied.read_text(encoding="utf-8") == "foreign\n"


# --- apply ------------------------------------------------------------------


def test_apply_writes_artifact_and_is_idempotent(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    desired = DesiredState(
        skills=(_skill(digest),),
        agents=(
            DesiredAgent(
                component_id="local/meu",
                host_id="gaara-local-meu",
                digest=_snapshot_agent(paths, tmp_path, "agent-src"),
                description="Agente",
                mode="primary",
                prompt_path="PROMPT.md",
                allowed_skill_host_ids=("minha",),
            ),
        ),
    )

    opencode.apply(paths, opencode.plan(paths, desired), desired)

    skill_target = opencode.opencode_config_dir() / "skills" / "minha" / "SKILL.md"
    agent_target = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"
    assert skill_target.is_file()
    agent_text = agent_target.read_text(encoding="utf-8")
    assert "# gaara:managed" in agent_text
    assert '"minha"' in agent_text

    second = opencode.plan(paths, desired)
    assert isinstance(second, Plan)
    assert second.by_action() == {"noop": 2}
    assert not second.has_changes


def test_agent_model_emitted_only_when_set(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "agent-src")
    with_model = DesiredAgent(
        component_id="local/meu",
        host_id="gaara-local-meu",
        digest=digest,
        description="Agente",
        mode="subagent",
        prompt_path="PROMPT.md",
        model="provider-a/model-a",
    )
    desired = DesiredState(agents=(with_model,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)
    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md").read_text(
        encoding="utf-8"
    )
    assert "model: provider-a/model-a" in text

    without = DesiredAgent(
        component_id="local/outro",
        host_id="gaara-local-outro",
        digest=digest,
        description="Agente",
        mode="subagent",
        prompt_path="PROMPT.md",
    )
    desired2 = DesiredState(agents=(without,))
    opencode.apply(paths, opencode.plan(paths, desired2), desired2)
    text2 = (opencode.opencode_config_dir() / "agents" / "gaara-local-outro.md").read_text(
        encoding="utf-8"
    )
    assert "model:" not in text2


def test_agent_network_emitted_via_permissions(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "agent-web")
    agent = DesiredAgent(
        component_id="local/web",
        host_id="gaara-local-web",
        digest=digest,
        description="Web agent",
        mode="subagent",
        prompt_path="PROMPT.md",
        permissions={"network": "allow"},
    )
    desired = DesiredState(agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)
    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-web.md").read_text(
        encoding="utf-8"
    )
    assert "tools:" not in text  # legacy field dropped by opencode v2.2.0
    assert "webfetch: true" not in text
    assert "websearch: true" not in text
    assert "permissions:" in text
    assert "  - action: webfetch" in text
    assert "  - action: websearch" in text
    assert "    effect: allow" in text
    assert "permission:" not in text  # singular key is unsupported by opencode v2.2.0


def test_agent_without_tools_has_no_blocks(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "agent-plain")
    agent = DesiredAgent(
        component_id="local/plain",
        host_id="gaara-local-plain",
        digest=digest,
        description="Plain agent",
        mode="subagent",
        prompt_path="PROMPT.md",
    )
    desired = DesiredState(agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)
    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-plain.md").read_text(
        encoding="utf-8"
    )
    assert "tools:" not in text  # legacy field dropped by opencode v2.2.0
    assert "permission:" not in text


# --- uninstall --------------------------------------------------------------


def test_uninstall_removes_unchanged(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    desired = DesiredState(skills=(_skill(digest),))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    skill_dir = opencode.opencode_config_dir() / "skills" / "minha"
    assert skill_dir.is_dir()

    ops = opencode.uninstall(paths)
    assert [op.action for op in ops] == ["remove"]
    assert not (skill_dir / "SKILL.md").exists()
    assert not skill_dir.exists()  # empty skill dir pruned
    assert (opencode.opencode_config_dir() / "skills").is_dir()  # shared dir kept


def test_uninstall_preserves_drifted(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    desired = DesiredState(skills=(_skill(digest),))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    skill_file = opencode.opencode_config_dir() / "skills" / "minha" / "SKILL.md"
    skill_file.write_text("# hand edited\n", encoding="utf-8")

    ops = opencode.uninstall(paths)
    assert ops[0].action == "preserve"
    assert ops[0].reason == "drift"
    assert skill_file.read_text(encoding="utf-8") == "# hand edited\n"


def test_uninstall_component_filter(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "s1"), slug="um")
    agent = _agent(_snapshot_agent(paths, tmp_path, "a1"), slug="dois")
    desired = DesiredState(skills=(skill,), agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    ops = opencode.uninstall(paths, component_ids=["local/um"])
    assert [op.component_id for op in ops] == ["local/um"]
    assert not (opencode.opencode_config_dir() / "skills" / "um").exists()
    assert (opencode.opencode_config_dir() / "agents" / "gaara-local-dois.md").is_file()


def test_uninstall_prunes_nested_subdirs_preserves_drifted_sibling(
    paths: Paths, tmp_path: Path
) -> None:
    root = tmp_path / "nested-src"
    (root / "assets").mkdir(parents=True)
    (root / "references" / "advisories").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    (root / "SKILL.md").write_text("# Nested\n", encoding="utf-8")
    (root / "assets" / "logo.txt").write_text("logo\n", encoding="utf-8")
    (root / "references" / "advisories" / "advisory.md").write_text("a\n", encoding="utf-8")
    (root / "scripts" / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    digest = snapshot(root, paths).digest

    nested = DesiredSkill(component_id="builtin/nested", host_id="nested", digest=digest)
    other = _skill(_snapshot_skill(paths, tmp_path, "other-src", body="# Other\n"), slug="outro")
    desired = DesiredState(skills=(nested, other))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    nested_dir = opencode.opencode_config_dir() / "skills" / "nested"
    assert (nested_dir / "references" / "advisories").is_dir()

    other_file = opencode.opencode_config_dir() / "skills" / "outro" / "SKILL.md"
    other_file.write_text("# drift\n", encoding="utf-8")

    ops = opencode.uninstall(paths, component_ids=["builtin/nested"])

    assert [op.action for op in ops] == ["remove", "remove", "remove", "remove"]
    assert not nested_dir.exists()  # root and nested empty subdirs pruned
    assert other_file.read_text(encoding="utf-8") == "# drift\n"  # drift preserved
    assert (opencode.opencode_config_dir() / "skills").is_dir()  # shared dir kept


# --- inspect ----------------------------------------------------------------


def _states(paths: Paths) -> set[tuple[str, str]]:
    return {(drift.kind, drift.state) for drift in opencode.inspect(paths)}


def test_inspect_states(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"))
    agent = _agent(_snapshot_agent(paths, tmp_path, "agent-src"))
    desired = DesiredState(skills=(skill,), agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    assert ("skill", "ok") in _states(paths)
    assert ("agent", "ok") in _states(paths)

    skill_file = opencode.opencode_config_dir() / "skills" / "minha" / "SKILL.md"
    skill_file.write_text("# mutated\n", encoding="utf-8")
    assert ("skill", "modified") in _states(paths)

    (skill_file.parent / "extra.txt").write_text("unmanaged\n", encoding="utf-8")
    assert ("skill", "unmanaged") in _states(paths)
    (skill_file.parent / "extra.txt").unlink()

    skill_file.unlink()
    assert ("skill", "missing") in _states(paths)

    (opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md").unlink()
    assert ("agent", "orphan") in _states(paths)


def test_inspect_ignores_pycache(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"))
    desired = DesiredState(skills=(skill,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    root = opencode.opencode_config_dir() / "skills" / "minha"
    cache = root / "__pycache__"
    cache.mkdir()
    (cache / "mod.cpython-312.pyc").write_bytes(b"\x00")
    assert ("skill", "unmanaged") not in _states(paths)

    (root / "extra.py").write_text("x", encoding="utf-8")
    assert ("skill", "unmanaged") in _states(paths)


def test_inspect_is_sorted(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"), slug="aaa")
    agent = _agent(_snapshot_agent(paths, tmp_path, "agent-src"), slug="bbb")
    desired = DesiredState(skills=(skill,), agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    drifts = opencode.inspect(paths)
    keys = [(drift.component_id, drift.kind, drift.path) for drift in drifts]
    assert keys == sorted(keys)


def test_plan_ops_sorted_by_kind_and_host_id(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "s"), slug="m")
    agent = _agent(_snapshot_agent(paths, tmp_path, "a"), slug="n")
    plan = opencode.plan(paths, DesiredState(skills=(skill,), agents=(agent,)))
    assert [op.kind for op in plan.ops] == ["agent", "skill"]


def test_exec_bit_and_bytes_preserved(paths: Paths, tmp_path: Path) -> None:
    root = tmp_path / "src"
    (root / "scripts").mkdir(parents=True)
    (root / "SKILL.md").write_text("# Skill\n", encoding="utf-8")
    script = root / "scripts" / "run.sh"
    script.write_text("echo ok\n", encoding="utf-8")
    os.chmod(script, 0o755)
    digest = snapshot(root, paths).digest

    desired = DesiredState(skills=(_skill(digest),))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    target = opencode.opencode_config_dir() / "skills" / "minha" / "scripts" / "run.sh"
    assert target.read_bytes() == script.read_bytes()
    if sys.platform != "win32":  # POSIX exec bit; Windows has no such bit
        assert target.stat().st_mode & 0o100


# --- security-review follow-ups (F-P5-7/8/9) --------------------------------


def test_local_skill_preferred_managed_by_other_component_falls_back(
    paths: Paths, tmp_path: Path
) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    # ``builtin/foo`` lands on host id ``foo``; a different component now owns it.
    builtin = DesiredSkill(component_id="builtin/foo", host_id="foo", digest=digest)
    builtin_state = DesiredState(skills=(builtin,))
    opencode.apply(paths, opencode.plan(paths, builtin_state), builtin_state)

    local = DesiredSkill(component_id="local/foo", host_id="foo", digest=digest)
    plan = opencode.plan(paths, DesiredState(skills=(local,)))
    # ``plan`` also reconciles: the now-undesired ``builtin/foo`` is planned for removal.
    create = next(op for op in plan.ops if op.action == "create")
    assert create.host_id == "gaara-local-foo"


def test_builtin_skill_managed_by_other_component_conflicts(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    local = DesiredSkill(component_id="local/foo", host_id="foo", digest=digest)
    local_state = DesiredState(skills=(local,))
    opencode.apply(paths, opencode.plan(paths, local_state), local_state)

    builtin = DesiredSkill(component_id="builtin/foo", host_id="foo", digest=digest)
    plan = opencode.plan(paths, DesiredState(skills=(builtin,)))
    assert plan.ops[0].action == "conflict"


def test_resolve_skill_host_ids_applies_fallback(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    occupied = opencode.opencode_config_dir() / "skills" / "minha"
    occupied.mkdir(parents=True)
    (occupied / "SKILL.md").write_text("user content\n", encoding="utf-8")

    resolved = opencode.resolve_skill_host_ids(paths, (_skill(digest),))
    assert resolved == {"local/minha": "gaara-local-minha"}


def test_resolve_skill_host_ids_matches_plan(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    skill = _skill(digest)
    desired = DesiredState(skills=(skill,))
    resolved = opencode.resolve_skill_host_ids(paths, (skill,))
    assert resolved[skill.component_id] == opencode.plan(paths, desired).ops[0].host_id


def test_agent_absolute_prompt_path_is_rejected(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "src")
    agent = DesiredAgent(
        component_id="local/meu",
        host_id="gaara-local-meu",
        digest=digest,
        description="Agente",
        mode="subagent",
        prompt_path="/etc/passwd",
    )
    with pytest.raises(opencode.AdapterError) as caught:
        opencode.plan(paths, DesiredState(agents=(agent,)))
    assert caught.value.code == "invalid_prompt_path"


def test_agent_prompt_path_escape_is_rejected(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "src")
    agent = DesiredAgent(
        component_id="local/meu",
        host_id="gaara-local-meu",
        digest=digest,
        description="Agente",
        mode="subagent",
        prompt_path="../escape.md",
    )
    with pytest.raises(opencode.AdapterError) as caught:
        opencode.plan(paths, DesiredState(agents=(agent,)))
    assert caught.value.code == "invalid_prompt_path"


def test_plan_skill_unreadable_target_maps_to_adapter_error(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_skill(paths, tmp_path, "src")
    desired = DesiredState(skills=(_skill(digest),))
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    skill_dir = opencode.opencode_config_dir() / "skills" / "minha"
    shutil.rmtree(skill_dir)
    skill_dir.write_text("not a directory\n", encoding="utf-8")  # managed path, wrong type

    with pytest.raises(opencode.AdapterError) as caught:
        opencode.plan(paths, desired)
    assert caught.value.code == "unmanaged_target"


# --- host reconcile: removals of stale managed artifacts --------------------


def _install(paths: Paths, desired: DesiredState) -> None:
    opencode.apply(paths, opencode.plan(paths, desired), desired)


def test_plan_removes_undesired_agent(paths: Paths, tmp_path: Path) -> None:
    agent = _agent(_snapshot_agent(paths, tmp_path, "agent-src"))
    _install(paths, DesiredState(agents=(agent,)))
    target = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"

    plan = opencode.plan(paths, DesiredState())  # empty → the installed agent is stale

    assert [(op.action, op.kind, op.component_id) for op in plan.ops] == [
        ("remove", "agent", "local/meu")
    ]
    assert plan.ops[0].path == str(target)
    assert target.is_file()  # plan is pure — nothing written


def test_plan_removal_agent_modified_is_conflict(paths: Paths, tmp_path: Path) -> None:
    agent = _agent(_snapshot_agent(paths, tmp_path, "agent-src"))
    _install(paths, DesiredState(agents=(agent,)))
    target = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"
    target.write_text(target.read_text(encoding="utf-8") + "hand edit\n", encoding="utf-8")

    op = opencode.plan(paths, DesiredState()).ops[0]
    assert (op.action, op.reason) == ("conflict", "modified since install")


def test_plan_removal_agent_unmarked_is_conflict(paths: Paths, tmp_path: Path) -> None:
    agent = _agent(_snapshot_agent(paths, tmp_path, "agent-src"))
    _install(paths, DesiredState(agents=(agent,)))
    target = opencode.opencode_config_dir() / "agents" / "gaara-local-meu.md"
    target.write_text("---\nmode: subagent\n---\nbody\n", encoding="utf-8")  # marker stripped

    op = opencode.plan(paths, DesiredState()).ops[0]
    assert (op.action, op.reason) == ("conflict", "unmanaged target")


def test_plan_removes_undesired_skill(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"))
    _install(paths, DesiredState(skills=(skill,)))

    op = opencode.plan(paths, DesiredState()).ops[0]
    assert (op.action, op.kind, op.component_id) == ("remove", "skill", "local/minha")


def test_plan_removal_skill_modified_is_conflict(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"))
    _install(paths, DesiredState(skills=(skill,)))
    target = opencode.opencode_config_dir() / "skills" / "minha" / "SKILL.md"
    target.write_text("# hand edited\n", encoding="utf-8")

    op = opencode.plan(paths, DesiredState()).ops[0]
    assert (op.action, op.reason) == ("conflict", "modified since install")


def test_apply_removes_undesired_skill_and_prunes(paths: Paths, tmp_path: Path) -> None:
    skill = _skill(_snapshot_skill(paths, tmp_path, "skill-src"))
    _install(paths, DesiredState(skills=(skill,)))
    skill_dir = opencode.opencode_config_dir() / "skills" / "minha"
    assert (skill_dir / "SKILL.md").is_file()

    empty = DesiredState()
    opencode.apply(paths, opencode.plan(paths, empty), empty)

    assert not skill_dir.exists()  # file unlinked, empty skill dir pruned
    assert (opencode.opencode_config_dir() / "skills").is_dir()  # shared dir kept
    assert opencode.load_inventory(paths).entries == []  # stale inventory entry dropped

    second = opencode.plan(paths, empty)  # idempotent: nothing left to remove
    assert second.ops == ()
    assert opencode.apply(paths, second, empty).ops == ()


def test_apply_removal_rejects_path_outside_managed_root(paths: Paths, tmp_path: Path) -> None:
    evil = tmp_path / "evil.txt"
    evil.write_text("keep me\n", encoding="utf-8")
    op = PlannedOp(
        action="remove",
        kind="agent",
        component_id="local/evil",
        host_id="gaara-local-evil",
        path=str(evil),  # outside agents/<host_id>.md
    )

    with pytest.raises(opencode.AdapterError) as caught:
        opencode.apply(paths, Plan(ops=(op,)), DesiredState())

    assert caught.value.code == "unmanaged_target"
    assert evil.is_file()  # never unlinked outside the managed root
