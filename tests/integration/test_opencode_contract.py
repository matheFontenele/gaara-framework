"""Byte-level contract for the generated host artifacts (docs/SPEC.md §10/§14).

Freezes the agent document shape (marker, frontmatter field order, permission order,
verbatim prompt body) and verifies a skill snapshot is copied byte-for-byte with the
executable bit preserved.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import yaml
from conftest import write_agent, write_skill

from gaara.adapters import opencode
from gaara.adapters.base import DesiredAgent, DesiredSkill, DesiredState
from gaara.paths import Paths
from gaara.store import snapshot


def _emitted_permissions(paths: Paths, slug: str, permissions: dict[str, str]) -> list[dict]:
    """Install a minimal agent declaring ``permissions`` and return the emitted rules."""
    source = write_agent(
        paths.agents_dir / slug,
        agent_yaml=(
            f"schema_version: 1\nname: {slug}\ndescription: {slug} agent\nprompt: PROMPT.md\n"
        ),
        prompt="# Body\n",
    )
    digest = snapshot(source, paths).digest
    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id=f"local/{slug}",
                host_id=f"gaara-local-{slug}",
                digest=digest,
                description=f"{slug} agent",
                mode="subagent",
                prompt_path="PROMPT.md",
                permissions=permissions,
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)
    text = (opencode.opencode_config_dir() / "agents" / f"gaara-local-{slug}.md").read_text(
        encoding="utf-8"
    )
    frontmatter = text[len("---\n") :].partition("\n---\n")[0]
    return yaml.safe_load(frontmatter)["permissions"]


def test_agent_artifact_contract(paths: Paths) -> None:
    component_id = "local/pesquisador"
    prompt = b"# Pesquisador\n\nlinha dois, verbo ad verbum.\n"
    source = write_agent(
        paths.agents_dir / "pesquisador",
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
        ),
        prompt=prompt.decode(),
    )
    digest = snapshot(source, paths).digest
    description = "Agente de pesquisa"
    mode = "primary"
    allowed = ("g-security", "outra-skill")

    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id=component_id,
                host_id="gaara-local-pesquisador",
                digest=digest,
                description=description,
                mode=mode,
                prompt_path="PROMPT.md",
                allowed_skill_host_ids=allowed,
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    target = opencode.opencode_config_dir() / "agents" / "gaara-local-pesquisador.md"
    artifact = target.read_bytes()

    header = (
        "---\n"
        f"# gaara:managed component={component_id} source={digest}\n"
        f"description: {json.dumps(description)}\n"
        f"mode: {mode}\n"
        "permissions:\n"
        "  - action: edit\n"
        '    resource: "*"\n'
        "    effect: deny\n"
        "  - action: skill\n"
        '    resource: "*"\n'
        "    effect: deny\n"
        "  - action: skill\n"
        '    resource: "g-security"\n'
        "    effect: allow\n"
        "  - action: skill\n"
        '    resource: "outra-skill"\n'
        "    effect: allow\n"
        "---\n"
    ).encode()

    # Frontmatter-first (marker inside it) + verbatim prompt body, no rewriting.
    assert artifact == header + prompt


def test_agent_description_cannot_inject_frontmatter(paths: Paths) -> None:
    """A hostile description must stay one JSON scalar; no frontmatter/body leak."""
    component_id = "local/injetor"
    prompt = b"# Body\n"
    hostile = "x\n---\npermissions: []"
    source = write_agent(
        paths.agents_dir / "injetor",
        agent_yaml=("schema_version: 1\nname: Injetor\ndescription: Injetor\nprompt: PROMPT.md\n"),
        prompt=prompt.decode(),
    )
    digest = snapshot(source, paths).digest
    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id=component_id,
                host_id="gaara-local-injetor",
                digest=digest,
                description=hostile,
                mode="primary",
                prompt_path="PROMPT.md",
                allowed_skill_host_ids=("g-security", "outra-skill"),
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-injetor.md").read_text(
        encoding="utf-8"
    )
    assert text.startswith("---\n")
    frontmatter, _, body = text[len("---\n") :].partition("\n---\n")
    data = yaml.safe_load(frontmatter)

    assert set(data) == {"description", "mode", "permissions"}  # marker is a comment
    assert data["description"] == hostile
    assert data["mode"] == "primary"
    assert data["permissions"] == [
        {"action": "edit", "resource": "*", "effect": "deny"},
        {"action": "skill", "resource": "*", "effect": "deny"},
        {"action": "skill", "resource": "g-security", "effect": "allow"},
        {"action": "skill", "resource": "outra-skill", "effect": "allow"},
    ]
    assert body == prompt.decode()  # permissions did not leak into the body


def test_agent_artifact_emits_model(paths: Paths) -> None:
    """A set model becomes a frontmatter line between ``mode:`` and ``permissions:``."""
    component_id = "local/modelado"
    prompt = b"# Modelado\n\nbody stays verbatim.\n"
    source = write_agent(
        paths.agents_dir / "modelado",
        agent_yaml=(
            "schema_version: 1\n"
            "name: Modelado\n"
            "description: Agente com modelo\n"
            "mode: subagent\n"
            "prompt: PROMPT.md\n"
        ),
        prompt=prompt.decode(),
    )
    digest = snapshot(source, paths).digest

    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id=component_id,
                host_id="gaara-local-modelado",
                digest=digest,
                description="Agente com modelo",
                mode="subagent",
                prompt_path="PROMPT.md",
                model="provider-a/model-a",
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-modelado.md").read_text(
        encoding="utf-8"
    )

    assert text.count("model: provider-a/model-a") == 1
    assert (
        text.index("mode:") < text.index("model: provider-a/model-a") < text.index("permissions:")
    )
    frontmatter = text[len("---\n") :].partition("\n---\n")[2]
    assert frontmatter.encode() == prompt  # body still verbatim


def test_agent_artifact_without_assigned_skills(paths: Paths) -> None:
    source = write_agent(
        paths.agents_dir / "solitario",
        agent_yaml=(
            "schema_version: 1\nname: Solitario\ndescription: Sozinho\nprompt: PROMPT.md\n"
        ),
        prompt="# Solitario\n",
    )
    digest = snapshot(source, paths).digest
    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id="local/solitario",
                host_id="gaara-local-solitario",
                digest=digest,
                description="Sozinho",
                mode="subagent",
                prompt_path="PROMPT.md",
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-solitario.md").read_text(
        encoding="utf-8"
    )
    assert "effect: deny" in text
    assert "effect: allow" not in text  # no allow lines when nothing is assigned


def test_agent_artifact_denies_network_via_permissions(paths: Paths) -> None:
    """Network deny rides on ``permissions:`` (singular ``permission:`` is ignored)."""
    component_id = "local/sem-rede"
    prompt = b"# Sem Rede\n"
    source = write_agent(
        paths.agents_dir / "sem-rede",
        agent_yaml=(
            "schema_version: 1\nname: Sem Rede\ndescription: Sem rede\nprompt: PROMPT.md\n"
        ),
        prompt=prompt.decode(),
    )
    digest = snapshot(source, paths).digest
    desired = DesiredState(
        agents=(
            DesiredAgent(
                component_id=component_id,
                host_id="gaara-local-sem-rede",
                digest=digest,
                description="Sem rede",
                mode="subagent",
                prompt_path="PROMPT.md",
                permissions={"network": "deny"},
                allowed_skill_host_ids=("g-security",),
            ),
        )
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-sem-rede.md").read_text(
        encoding="utf-8"
    )
    frontmatter, _, body = text[len("---\n") :].partition("\n---\n")
    data = yaml.safe_load(frontmatter)

    assert "permission" not in data  # no top-level singular key
    assert "tools" not in data  # legacy field dropped by opencode v2.2.0
    assert {"action": "webfetch", "resource": "*", "effect": "deny"} in data["permissions"]
    assert {"action": "websearch", "resource": "*", "effect": "deny"} in data["permissions"]
    assert {"action": "skill", "resource": "g-security", "effect": "allow"} in data["permissions"]
    assert body == prompt.decode()


def test_agent_artifact_emits_declared_permissions_in_pinned_order(paths: Paths) -> None:
    """A builtin-shaped manifest (shell: ask, network: deny) pins the derived rules.

    Order is fixed (read, edit, shell, subagent, webfetch, websearch) regardless of the
    declaration/dict order — here ``shell`` is declared before ``network`` but must emit
    before the network fan-out.
    """
    rules = _emitted_permissions(paths, "explorer", {"shell": "ask", "network": "deny"})
    assert rules == [
        {"action": "edit", "resource": "*", "effect": "deny"},
        {"action": "shell", "resource": "*", "effect": "ask"},
        {"action": "webfetch", "resource": "*", "effect": "deny"},
        {"action": "websearch", "resource": "*", "effect": "deny"},
        {"action": "skill", "resource": "*", "effect": "deny"},
    ]


def test_agent_artifact_shell_deny_emits_shell_rule(paths: Paths) -> None:
    rules = _emitted_permissions(paths, "sem-shell", {"shell": "deny"})
    assert {"action": "shell", "resource": "*", "effect": "deny"} in rules
    # ``edit`` is always derived from the absence of a ``write`` capability.
    assert {"action": "edit", "resource": "*", "effect": "deny"} in rules
    # Other undeclared actions emit no rule (the host default applies).
    assert not any(rule["action"] in {"read", "subagent"} for rule in rules)


def test_agent_artifact_subagent_allow_emits_subagent_rule(paths: Paths) -> None:
    rules = _emitted_permissions(paths, "orquestrador", {"subagent": "allow"})
    assert {"action": "subagent", "resource": "*", "effect": "allow"} in rules


def test_agent_artifact_skips_undeclared_and_writes_as_edit(paths: Paths) -> None:
    """``write`` maps to ``edit``; ``mcp`` has no host action (documented no-op)."""
    rules = _emitted_permissions(paths, "escritor", {"write": "deny", "mcp": "allow"})
    assert {"action": "edit", "resource": "*", "effect": "deny"} in rules
    actions = {rule["action"] for rule in rules}
    assert "mcp" not in actions  # no host action
    assert actions.isdisjoint({"read", "shell", "subagent", "webfetch", "websearch"})


def test_agent_artifact_preserves_network_allow_fan_out(paths: Paths) -> None:
    rules = _emitted_permissions(paths, "pesquisador", {"network": "allow", "shell": "deny"})
    assert rules[:4] == [
        {"action": "edit", "resource": "*", "effect": "deny"},
        {"action": "shell", "resource": "*", "effect": "deny"},
        {"action": "webfetch", "resource": "*", "effect": "allow"},
        {"action": "websearch", "resource": "*", "effect": "allow"},
    ]


def test_skill_artifact_preserved_byte_for_byte(paths: Paths) -> None:
    source = write_skill(paths.skills_dir / "coletor", body="# Coletor\n", frontmatter="")
    script = source / "scripts" / "run.sh"
    script.parent.mkdir(parents=True)
    script.write_bytes(b"#!/bin/sh\necho ok\n")
    os.chmod(script, 0o755)
    digest = snapshot(source, paths).digest

    desired = DesiredState(
        skills=(DesiredSkill(component_id="local/coletor", host_id="coletor", digest=digest),)
    )
    opencode.apply(paths, opencode.plan(paths, desired), desired)

    target_dir = opencode.opencode_config_dir() / "skills" / "coletor"
    assert (target_dir / "SKILL.md").read_bytes() == (source / "SKILL.md").read_bytes()
    target_script: Path = target_dir / "scripts" / "run.sh"
    assert target_script.read_bytes() == script.read_bytes()
    if sys.platform != "win32":  # POSIX exec bit; Windows has no such bit
        assert target_script.stat().st_mode & 0o100
