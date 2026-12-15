"""Phase 7 acceptance criteria (docs/PROJECT_SPEC.md §6).

One owner test per criterion covered here. Each test is self-contained and offline,
driven through the public ``gaara.*`` API and the CLI against the shared ``paths``
fixture (no real host, no network).
"""

from __future__ import annotations

import json
import multiprocessing
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest
from conftest import write_agent, write_skill
from typer.testing import CliRunner

from gaara import discovery, profiles, resolver, security
from gaara.adapters import opencode
from gaara.cli import app
from gaara.paths import Paths
from gaara.store import snapshot

runner = CliRunner()

REPO_ROOT = Path(__file__).resolve().parents[2]

SKILL_SLUG = "coletor-codigo"
SKILL_ID = f"local/{SKILL_SLUG}"
AGENT_A = "agente-a"
AGENT_A_ID = f"local/{AGENT_A}"
AGENT_B = "agente-b"
AGENT_B_ID = f"local/{AGENT_B}"


def _skill(paths: Paths, *, slug: str = SKILL_SLUG, tag: str = "coding") -> Path:
    directory = write_skill(paths.skills_dir / slug)
    (directory / "skill.yaml").write_text(
        f"schema_version: 1\nname: Coletor\ndescription: skill de teste\ntags: [{tag}]\n",
        encoding="utf-8",
    )
    return directory


def _agent(paths: Paths, slug: str, *, tag: str = "coding") -> Path:
    return write_agent(
        paths.agents_dir / slug,
        agent_yaml=(
            "schema_version: 1\n"
            f"name: {slug}\n"
            "description: agente de teste\n"
            "prompt: PROMPT.md\n"
            "tags: [test]\n"
            f"accepted_skill_tags: [{tag}]\n"
        ),
    )


def _profile(paths: Paths, assignments: dict[str, list[str]]) -> None:
    profiles.create(paths, "default")
    profile = profiles.load_global(paths, "default")
    profile.agents = {agent_id: True for agent_id in assignments}
    assigned = {skill for skills in assignments.values() for skill in skills}
    profile.skills = {skill_id: True for skill_id in assigned}
    profile.assignments = {agent_id: list(skills) for agent_id, skills in assignments.items()}
    profiles.save_global(paths, profile)


def _tree(root: Path) -> dict[str, bytes | None]:
    """Recursive content snapshot; ``None`` marks a directory."""
    result: dict[str, bytes | None] = {}
    if not root.exists():
        return result
    for path in sorted(root.rglob("*")):
        relative = str(path.relative_to(root))
        result[relative] = path.read_bytes() if path.is_file() else None
    return result


# --- criterion 6: one skill can belong to multiple agents -------------------


def test_criterion_06_skill_assigned_to_multiple_agents(paths: Paths) -> None:
    _skill(paths)
    _agent(paths, AGENT_A)
    _agent(paths, AGENT_B)
    _profile(paths, {AGENT_A_ID: [SKILL_ID], AGENT_B_ID: [SKILL_ID]})

    effective = resolver.resolve(paths)

    assert resolver.assigned_skills(effective, AGENT_A_ID) == [SKILL_ID]
    assert resolver.assigned_skills(effective, AGENT_B_ID) == [SKILL_ID]

    for agent_id in (AGENT_A_ID, AGENT_B_ID):
        candidates = {
            suggestion.id for suggestion in resolver.candidate_skills(paths, effective, agent_id)
        }
        assert SKILL_ID not in candidates  # already assigned -> not a suggestion


# --- criterion 15: dry-run writes nothing -----------------------------------


def test_criterion_15_dry_run_writes_nothing(paths: Paths) -> None:
    _skill(paths)
    _agent(paths, AGENT_A, tag="coding")
    assert runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_A_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["skill", "assign", SKILL_ID, AGENT_A_ID]).exit_code == 0

    host = opencode.opencode_config_dir()
    before = _tree(host)

    dry = runner.invoke(app, ["install", "--dry-run"])
    assert dry.exit_code == 0, dry.stdout
    assert "would" in dry.stdout
    assert _tree(host) == before  # nothing materialized

    applied = runner.invoke(app, ["install"])
    assert applied.exit_code == 0, applied.stdout
    after = _tree(host)
    assert after != before  # a real install does write
    assert any(key.replace("\\", "/").startswith("skills/") for key in after)
    assert any(key.replace("\\", "/").startswith("agents/") for key in after)


# --- criterion 16: OpenCode version pinned with a contract test -------------


def test_criterion_16_pinned_opencode_version() -> None:
    assert isinstance(opencode.ADAPTER_VERSION, str) and opencode.ADAPTER_VERSION

    spike = (REPO_ROOT / "docs" / "OPENCODE_SPIKE.md").read_text(encoding="utf-8")
    assert "2.2.0" in spike  # host version the adapter targets

    contract = REPO_ROOT / "tests" / "integration" / "test_opencode_contract.py"
    assert contract.is_file()  # CI gate pinning the host contract


# --- criterion 17: scope documented as exposure, not isolation -------------


def test_criterion_17_scope_documented_not_isolation() -> None:
    spike = (REPO_ROOT / "docs" / "OPENCODE_SPIKE.md").read_text(encoding="utf-8").lower()
    model = (REPO_ROOT / "docs" / "SECURITY_MODEL.md").read_text(encoding="utf-8").lower()

    assert "native_per_agent" in spike  # the capability-matrix term

    caveats = (
        "exposure",
        "exposição",
        "not confidentiality",
        "não é confidencialidade",
        "não é isolamento",
    )
    assert any(token in spike for token in caveats)
    assert any(token in model for token in caveats)


# --- criterion 21: concurrent state update is not lost ----------------------
#
# The worker is a module-level function so it is picklable. Linux provides both
# ``spawn`` and ``fork``; ``fork`` is used as a fallback if the runtime cannot
# re-import this module under ``spawn`` (which would make the child crash before
# it ever touches the lock).


def _locked_append(payload: tuple[str, str, str]) -> None:
    from gaara.fsutil import atomic_write_text, file_lock

    shared, lock, marker = payload
    with file_lock(Path(lock)):
        path = Path(shared)
        data: list[str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        time.sleep(0.05)  # widen the RMW window; safe only because the lock is held
        data.append(marker)
        atomic_write_text(path, json.dumps(data))


def _run_concurrent_append(payloads: list[tuple[str, str, str]]) -> None:
    for method in ("spawn", "fork"):
        procs: list[multiprocessing.Process] = []
        try:
            ctx = multiprocessing.get_context(method)
            procs = [ctx.Process(target=_locked_append, args=(payload,)) for payload in payloads]
            for proc in procs:
                proc.start()
            for proc in procs:
                proc.join(10)
            if all(proc.exitcode == 0 for proc in procs):
                return
        except (ValueError, RuntimeError):  # method unavailable on this platform
            continue
        finally:
            for proc in procs:
                if proc.is_alive():
                    proc.terminate()
    pytest.fail("could not run the two concurrent processes")


def test_criterion_21_concurrent_state_update_is_not_lost(paths: Paths) -> None:
    shared = paths.state / "concurrent.json"
    lock = paths.locks_dir / "host.lock"
    _run_concurrent_append(
        [
            (str(shared), str(lock), "alpha"),
            (str(shared), str(lock), "beta"),
        ]
    )

    markers = json.loads(shared.read_text(encoding="utf-8"))
    assert sorted(markers) == ["alpha", "beta"]  # no update was lost


# --- criterion 22: Linux is the only declared OS ----------------------------


def test_criterion_22_linux_is_the_only_declared_os() -> None:
    if platform.system() != "Linux":
        pytest.skip("MVP targets Linux only")

    readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    spec = (REPO_ROOT / "docs" / "PROJECT_SPEC.md").read_text(encoding="utf-8")
    assert "Linux" in readme
    assert "Linux" in spec
    assert platform.system() == "Linux"


# --- criterion 23: no skill script is ever executed -------------------------


def test_criterion_23_no_skill_script_is_executed(
    paths: Paths, monkeypatch: pytest.MonkeyPatch
) -> None:
    skill_dir = _skill(paths)
    scripts = skill_dir / "scripts"
    scripts.mkdir()
    (scripts / "run.sh").write_text("#!/bin/sh\necho pwned\n", encoding="utf-8")
    (scripts / "tool.py").write_text("print('pwned')\n", encoding="utf-8")

    fired: list[str] = []

    def _trap(name: str) -> Any:
        def trap(*args: object, **kwargs: object) -> None:
            fired.append(name)
            raise AssertionError(f"script executed: {name}")

        return trap

    for attr in ("run", "Popen", "call", "check_output"):
        monkeypatch.setattr(subprocess, attr, _trap(f"subprocess.{attr}"))
    for attr in ("system", "execv", "execve", "spawnv"):
        monkeypatch.setattr(os, attr, _trap(f"os.{attr}"))

    # Discovery, snapshot and a direct static scan: no execution anywhere.
    discovery.discover(paths)
    snap = snapshot(skill_dir, paths)
    security.scan_directory(snap.path)

    # Full CLI audit over the stored component.
    enabled = runner.invoke(app, ["skill", "enable", SKILL_ID, "--yes"])
    assert enabled.exit_code == 0, enabled.stdout
    audited = runner.invoke(app, ["audit", "--all"])
    assert audited.exit_code == 0, audited.stdout

    assert fired == []
