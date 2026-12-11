# Researcher (web) + adapter tools/network Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Teach the OpenCode adapter to emit `tools` + network permission, then add a `builtin/researcher` agent (web) and a `builtin/web-research` skill to the starter pack.

**Architecture:** `DesiredAgent` gains `tools`/`network`, populated by `_desired_state` from the agent manifest and emitted by `_agent_artifact`. The new packages are seeded under `packages/`, wired into the orchestrator routing, and added to the frozen builtin digest vector.

**Tech Stack:** Python 3.12, pydantic, Typer; pytest.

**Spec:** `docs/planning/2026-12-11-gaara-researcher-design.md`

## Global Constraints

- Linux only; OpenCode v2.2.0 host.
- Agent frontmatter keys: `tools: {<name>: true}`, `permission: {webfetch, websearch: allow|ask|deny}`.
- GAARA permissions vocabulary: `{read|write|shell|network|mcp|subagent: allow|ask|deny}`; only `network` is mapped to the host.
- Adapter emission must stay **backwards compatible**: an agent with no `tools`/`network` produces the exact previous artifact.
- `packages/builtin-digests.json` is a frozen `gaara-tree-v1` vector; it must list exactly the starter set (test `test_builtin_digests.py`).
- `GAARA_PACKAGES_HOME` gates builtin discovery.
- `ruff check .` clean and full `pytest` green before each commit.

## Review Focus

- An agent with no `tools`/`network` must produce the same artifact as before (no empty `tools:`/`permission:` blocks) — test it.
- `tools`/`network` from the manifest must reach the generated host file end-to-end (`_desired_state` → adapter) — test it.
- The new `builtin/researcher` and `builtin/web-research` must be discovered, and `builtin-digests.json` + `EXPECTED_IDS` must match exactly the starter set — test it.
- Editing `orchestrator/agent.yaml` must update its recorded digest — covered by the digest test.
- A malformed `permissions.network` value must not crash the artifact render (only `allow|ask|deny` are valid; the manifest validator already enforces this) — rely on the manifest validator; assert a valid value renders.

---

### Task 1: Adapter emits `tools` + network permission

**Files:**
- Modify: `src/gaara/adapters/base.py` (`DesiredAgent`)
- Modify: `src/gaara/adapters/opencode/__init__.py` (`_agent_artifact`)
- Modify: `src/gaara/cli/__init__.py` (`_desired_state`)
- Test: `tests/unit/test_adapter.py` (append), `tests/integration/test_agent_web.py` (create)

**Interfaces:**
- Produces: `DesiredAgent(..., tools: tuple[str, ...] = (), network: str | None = None)`.
- Consumes: agent manifest `tools: list[str]` and `permissions: dict[str, Effect]`.

- [ ] **Step 1: Write the failing tests**

Append to `tests/unit/test_adapter.py`:

```python
def test_agent_tools_and_network_emitted(paths: Paths, tmp_path: Path) -> None:
    digest = _snapshot_agent(paths, tmp_path, "agent-web")
    agent = DesiredAgent(
        component_id="local/web",
        host_id="gaara-local-web",
        digest=digest,
        description="Web agent",
        mode="subagent",
        prompt_path="PROMPT.md",
        tools=("webfetch", "websearch"),
        network="allow",
    )
    desired = DesiredState(agents=(agent,))
    opencode.apply(paths, opencode.plan(paths, desired), desired)
    text = (opencode.opencode_config_dir() / "agents" / "gaara-local-web.md").read_text(
        encoding="utf-8"
    )
    assert "tools:" in text
    assert "  webfetch: true" in text
    assert "  websearch: true" in text
    assert "permission:" in text
    assert "  webfetch: allow" in text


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
    assert "tools:" not in text
    assert "permission:" not in text
```

Create `tests/integration/test_agent_web.py`:

```python
"""A manifest with tools/network reaches the generated OpenCode agent (web)."""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador-web"
AGENT_ID = f"local/{AGENT_SLUG}"


def test_web_agent_materializes_tools_and_permission(paths: Paths) -> None:
    write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador Web\n"
            "description: pesquisa externa\n"
            "prompt: PROMPT.md\n"
            "mode: subagent\n"
            "tools: [webfetch, websearch]\n"
            "permissions:\n"
            "  network: allow\n"
        ),
    )
    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"])
    assert result.exit_code == 0, result.stdout
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    text = (host / "agents" / "gaara-local-pesquisador-web.md").read_text(encoding="utf-8")
    assert "  webfetch: true" in text
    assert "  webfetch: allow" in text
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/unit/test_adapter.py -k "tools_and_network or without_tools" tests/integration/test_agent_web.py -v`
Expected: FAIL (`DesiredAgent` has no `tools`; no `tools:` in artifact).

- [ ] **Step 3: Add fields to `DesiredAgent` in `src/gaara/adapters/base.py`**

```python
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
    tools: tuple[str, ...] = ()
    network: str | None = None
```

- [ ] **Step 4: Emit the blocks in `_agent_artifact` (opencode adapter)**

After the `if agent.model:` block and before the `permissions:` list:

```python
    if agent.tools:
        lines.append("tools:")
        for tool in agent.tools:
            lines.append(f"  {tool}: true")
    if agent.network:
        lines.append("permission:")
        lines.append(f"  webfetch: {agent.network}")
        lines.append(f"  websearch: {agent.network}")
```

- [ ] **Step 5: Populate them in `_desired_state` (`src/gaara/cli/__init__.py`)**

Inside the agent loop, compute from `manifest_obj`, then pass to `DesiredAgent`:

```python
        tools = tuple(getattr(manifest_obj, "tools", None) or ())
        permissions = getattr(manifest_obj, "permissions", None) or {}
        network_value = permissions.get("network")
        network = getattr(network_value, "value", network_value)
        # ... existing DesiredAgent(...) call gains:
        #     tools=tools,
        #     network=network,
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `pytest tests/unit/test_adapter.py tests/integration/test_agent_web.py -v`
Expected: PASS.

- [ ] **Step 7: Commit**

```bash
git add src/gaara/adapters/base.py src/gaara/adapters/opencode/__init__.py src/gaara/cli/__init__.py tests/unit/test_adapter.py tests/integration/test_agent_web.py
git commit -m "feat(adapter): emit agent tools + network permission into the host artifact"
```

---

### Task 2: Researcher agent + web-research skill + routing + digest vector

**Files:**
- Create: `packages/agents/researcher/agent.yaml`, `packages/agents/researcher/PROMPT.md`
- Create: `packages/skills/web-research/skill.yaml`, `packages/skills/web-research/SKILL.md`
- Modify: `packages/agents/orchestrator/agent.yaml` (routing)
- Modify: `packages/builtin-digests.json`, `tests/integration/test_builtin_digests.py`

**Interfaces:**
- Produces: `builtin/researcher` (agent) and `builtin/web-research` (skill) discoverable when `GAARA_PACKAGES_HOME=<repo>/packages`.

- [ ] **Step 1: Create `packages/agents/researcher/agent.yaml`**

```yaml
schema_version: 1
id: builtin/researcher
name: Researcher
description: Researches external sources (web) and reports findings with citations; read-only locally.
mode: subagent
model: 9router/Alucom
tags: [research, web]
accepted_skill_tags: [research, web]
capabilities: [read, network]
tools: [webfetch, websearch]
permissions:
  network: allow
  shell: deny
```

- [ ] **Step 2: Create `packages/agents/researcher/PROMPT.md`**

A prompt in the style of `packages/agents/explorer/PROMPT.md`: role (external research),
what to do (search the web, read sources, compare, report with URLs), rules (cite every
claim with a URL, do not fabricate sources, read-only locally, no local edits).

- [ ] **Step 3: Create `packages/skills/web-research/skill.yaml`**

```yaml
schema_version: 1
id: builtin/web-research
name: Web Research
description: Search external sources, evaluate credibility, and report findings with citations.
tags: [research, web]
entrypoint: SKILL.md
```

- [ ] **Step 4: Create `packages/skills/web-research/SKILL.md`**

Frontmatter (`name:` / `description:`) + body in the style of
`packages/skills/codebase-research/SKILL.md`: how to search, weigh sources, cite URLs,
avoid fabrication, and structure the report.

- [ ] **Step 5: Add the researcher to orchestrator routing**

In `packages/agents/orchestrator/agent.yaml`, append `- builtin/researcher` to
`routing.delegates_to`.

- [ ] **Step 6: Update `EXPECTED_IDS` in `tests/integration/test_builtin_digests.py`**

Add `"builtin/researcher"` and `"builtin/web-research"` to the set.

- [ ] **Step 7: Regenerate `packages/builtin-digests.json`**

Run:
```bash
.venv/bin/python - <<'PY'
import json, os
from pathlib import Path
os.environ["GAARA_PACKAGES_HOME"] = str(Path("packages").resolve())
from gaara import discovery
from gaara.paths import Paths
from gaara.store import snapshot
paths = Paths()
shown = discovery.discover(paths).candidates
data = {c.id: snapshot(c.source_path, paths).digest for c in shown}
Path("packages/builtin-digests.json").write_text(
    json.dumps(dict(sorted(data.items())), indent=2) + "\n", encoding="utf-8"
)
print(json.dumps(dict(sorted(data.items())), indent=2))
PY
```
Verify the JSON lists exactly the 12 starter ids and that `builtin/orchestrator`'s digest
changed (routing edit).

- [ ] **Step 8: Run the builtin tests**

Run: `pytest tests/integration/test_builtin_digests.py tests/unit/test_builtin.py -v`
Expected: PASS.

- [ ] **Step 9: Commit**

```bash
git add packages/agents/researcher packages/skills/web-research packages/agents/orchestrator/agent.yaml packages/builtin-digests.json tests/integration/test_builtin_digests.py
git commit -m "feat(pack): add builtin/researcher agent + web-research skill; route from orchestrator"
```

---

### Task 3: Documentation

**Files:**
- Modify: `docs/USAGE.md` (roster note if it lists builtins)
- Modify: `docs/ROADMAP.md` (the builtin vector line: 10 → 12)

**Interfaces:** none (prose).

- [ ] **Step 1: `docs/ROADMAP.md`** — update the builtin count line (`vetor congelado ... dos 10 builtins` → `12`), and mention `researcher`/`web-research` where the starter pack is listed.

- [ ] **Step 2: `docs/USAGE.md`** — if a starter-pack roster is listed, add the researcher and web-research.

- [ ] **Step 3: Commit**

```bash
git add docs/USAGE.md docs/ROADMAP.md docs/planning/2026-12-11-gaara-researcher-design.md docs/planning/2026-12-11-gaara-researcher-plan.md
git commit -m "docs: roster and roadmap for researcher + web-research"
```

---

### Task 4: Enable + install in the user's environment (confirm before running)

**Files:** none (CLI only).

- [ ] **Step 1: Confirm with the user** (this mutates the real profile + host).

- [ ] **Step 2: Run** (only after confirmation)

```bash
gaara agent enable builtin/researcher --yes --apply
gaara agent skills add builtin/researcher builtin/web-research --apply --yes
gaara list
```
Expected: `builtin/researcher` enabled; `builtin/web-research` installed; the researcher's
host file contains `tools:`/`webfetch: true`.

---

## Final Gate

Run:
```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -o addopts="" -q
node --test src/gaara/plugin/opencode/agents.test.mjs
```
Expected: ruff clean; full pytest green; node tests pass. Then `git push origin main`.
