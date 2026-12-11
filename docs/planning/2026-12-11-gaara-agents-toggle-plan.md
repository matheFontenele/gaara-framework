# GAARA agents toggle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A `/gaara_agents` panel command that lists every GAARA agent (enabled and disabled) and toggles enable/disable with immediate effect on the OpenCode host.

**Architecture:** The CLI gains `list --json` (machine-readable component state) and `--apply` on `agent enable/disable` (apply materializes; disable also removes that one agent from the host). The panel reads the GAARA list through the CLI (the host list only has installed agents), parses it with a pure helper, and shells out to toggle.

**Tech Stack:** Python 3.12, Typer, Rich; OpenCode v2.2.0 TUI plugin (TSX + pure `.mjs`); `node:test`; pytest.

**Spec:** `docs/planning/2026-12-11-gaara-agents-toggle-design.md`

## Global Constraints

- Linux only; OpenCode v2.2.0 host.
- `enabled` lives in the GAARA registry; `list`/`_desired_state` read it.
- `gaara install` never removes disabled components; targeted removal uses `opencode.uninstall(paths, [component_id])` under `paths.locks_dir / "host.lock"`.
- Host agent file: `opencode_config_dir()/agents/<host_id>.md`; local origin host id is `gaara-local-<slug>` (`opencode.host_id_for`).
- Panel is read-only when `runner.json` is missing; writes only through the CLI.
- Exit codes: `EXIT_USAGE = 1`, `EXIT_SECURITY = 3`.
- `ruff check .` clean and full `pytest` green before each commit.

## Review Focus

- `list --json` must be pure JSON on stdout (no Rich table, no dim lines) so `JSON.parse` succeeds — test it parses.
- A discovered-but-disabled agent must still appear in `list --json` with `enabled: false` — test it.
- `disable --apply` must remove the agent's host file; `enable --apply` must create it — test both.
- Toggling twice (enable→enable, disable→disable) must be idempotent, exit 0 — test it.
- Panel helper tolerates bad/empty JSON (`agentRows("not json")` → `[]`) — test it.

---

### Task 1: CLI `list --json` + `agent enable/disable --apply`

**Files:**
- Modify: `src/gaara/cli/__init__.py` (`list` command; `agent_enable`; `agent_disable`)
- Test: `tests/integration/test_agent_toggle_cli.py` (create)

**Interfaces:**
- Consumes: `_merged(paths, project_root)`, `Component` fields (`id, kind, scope, lifecycle, audit_status, enabled, digest`), `_apply_to_host`, `opencode.uninstall(paths, component_ids)`, `file_lock`.
- Produces: `gaara list --json` (stdout = `json.dumps([{id, kind, scope, lifecycle, audit, enabled}])`, sorted by id); `gaara agent enable <id> --apply`; `gaara agent disable <id> --apply`.

- [ ] **Step 1: Write the failing tests**

```python
"""``gaara list --json`` and ``agent enable/disable --apply`` (host materialization)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara.adapters import opencode
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"


def _agent(paths: Paths) -> Path:
    return write_agent(
        paths.agents_dir / AGENT_SLUG,
        agent_yaml=(
            "schema_version: 1\n"
            "name: Pesquisador\n"
            "description: Agente de pesquisa\n"
            "prompt: PROMPT.md\n"
        ),
    )


def _host_agent() -> Path:
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    return host / "agents" / "gaara-local-pesquisador.md"


def test_list_json_includes_disabled_agent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["list", "--json"])
    assert result.exit_code == 0, result.stdout
    data = json.loads(result.stdout)
    row = next(item for item in data if item["id"] == AGENT_ID)
    assert row["kind"] == "agent"
    assert row["enabled"] is False


def test_enable_apply_creates_host_file(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"])
    assert result.exit_code == 0, result.stdout
    assert _host_agent().is_file()


def test_disable_apply_removes_host_file(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes", "--apply"]).exit_code == 0
    assert _host_agent().is_file()
    result = runner.invoke(app, ["agent", "disable", AGENT_ID, "--apply"])
    assert result.exit_code == 0, result.stdout
    assert not _host_agent().exists()


def test_toggle_is_idempotent(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
    assert runner.invoke(app, ["agent", "disable", AGENT_ID]).exit_code == 0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/integration/test_agent_toggle_cli.py -v`
Expected: FAIL (`--json`/`--apply` unknown option).

- [ ] **Step 3: Implement in `src/gaara/cli/__init__.py`**

`list` — add the flag and an early JSON return (before the table loop):

```python
def list_components(
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
    json_output: bool = typer.Option(False, "--json", help="Emit machine-readable JSON only."),
) -> None:
    """List every discovered/registered component (agents and skills)."""
    paths = _paths()
    components, issues = _merged(paths, _project_root(project))
    if json_output:
        console.print(
            json.dumps(
                [
                    {
                        "id": c.id,
                        "kind": c.kind,
                        "scope": c.scope,
                        "lifecycle": "snapshotted" if c.digest else c.lifecycle,
                        "audit": c.audit_status,
                        "enabled": c.enabled,
                    }
                    for c in sorted(components, key=lambda c: c.id)
                ]
            )
        )
        raise typer.Exit(0)
    if not components:
        ...
```

`agent_enable` — add `apply` and apply at the end:

```python
apply: bool = (typer.Option(False, "--apply", help="Also materialize to the host."),)
# ... after profile option, last param
_enable(...)  # existing call
if apply:
    _apply_to_host(paths, project_root, name)
```

`agent_disable` — add `apply` and remove from the host:

```python
def agent_disable(
    component_id: str = typer.Argument(..., help="Agent id, e.g. local/meu-agente"),
    apply: bool = typer.Option(False, "--apply", help="Also remove this agent from the host."),
    project: str | None = typer.Option(None, help="Project root for .gaara/ agents."),
) -> None:
    """Disable an agent without deleting its package."""
    paths = _paths()
    project_root = _project_root(project)
    resolved = _resolve_component_id(paths, component_id, Kind.agent.value, project_root)
    _disable(paths, resolved, project_root, "agent")
    if apply:
        with file_lock(paths.locks_dir / "host.lock"):
            ops = opencode.uninstall(paths, [resolved])
        for op in ops:
            console.print(
                f"removed: {op.path}" if op.action == "remove" else f"{op.action}: {op.path}"
            )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/integration/test_agent_toggle_cli.py -v`
Expected: PASS (all 4).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/cli/__init__.py tests/integration/test_agent_toggle_cli.py
git commit -m "feat(cli): list --json and agent enable/disable --apply (host materialization)"
```

---

### Task 2: `agentRows` pure helper

**Files:**
- Modify: `src/gaara/plugin/opencode/agents.mjs`
- Test: `src/gaara/plugin/opencode/agents.test.mjs`

**Interfaces:**
- Consumes: `list --json` output — `Array<{id?: string, kind?: string, enabled?: boolean}>`.
- Produces: `agentRows(jsonText) -> Array<{ id: string, enabled: boolean }>` — parses, keeps `kind === "agent"`, sorted by id; bad JSON or non-array → `[]`.

- [ ] **Step 1: Write the failing test** (append to `agents.test.mjs`)

```js
import { agentRows } from "./agents.mjs";

test("agentRows parses list --json and keeps agents", () => {
  const text = JSON.stringify([
    { id: "local/a", kind: "agent", enabled: true },
    { id: "local/s", kind: "skill", enabled: true },
    { id: "local/b", kind: "agent", enabled: false },
  ]);
  assert.deepEqual(agentRows(text), [
    { id: "local/a", enabled: true },
    { id: "local/b", enabled: false },
  ]);
});

test("agentRows tolerates bad/empty JSON", () => {
  assert.deepEqual(agentRows("not json"), []);
  assert.deepEqual(agentRows("{}"), []);
});
```

- [ ] **Step 2: Run to verify failure**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: FAIL (`agentRows is not a function`).

- [ ] **Step 3: Implement `agentRows(jsonText)` in `agents.mjs`**

`try { JSON.parse } catch { return [] }`; require `Array.isArray`; keep entries with `kind === "agent"` and a string `id`, map to `{id, enabled: Boolean(enabled)}`, sort by id.

- [ ] **Step 4: Run to verify pass**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: PASS (10 node tests).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/plugin/opencode/agents.mjs src/gaara/plugin/opencode/agents.test.mjs
git commit -m "feat(plugin): agentRows helper (parse list --json)"
```

---

### Task 3: Panel `/gaara_agents`

**Files:**
- Modify: `src/gaara/plugin/opencode/tui.tsx`

**Interfaces:**
- Consumes: `agentRows` (from `./agents.mjs`); existing `runGaara`, `runnerCommand`, `shortName`, `spawnSync`, `refresh`, `context.ui.dialog.select/confirm`.
- Produces (internal closure): `listAgents() -> Promise<void>`; keymap command `id: "gaara.agents"`, `slash: { name: "gaara_agents" }`.

- [ ] **Step 1: Add import** — add `agentRows` to the `./agents.mjs` import.

- [ ] **Step 2: Add `listAgents()`**

```tsx
const listAgents = async () => {
  const { ok, out } = runGaara(["list", "--json"]);
  if (!ok) {
    context.ui.toast.show({ message: "Gaara: falha ao listar agentes", variant: "error" });
    return;
  }
  const rows = agentRows(out);
  if (rows.length === 0) {
    context.ui.toast.show({ message: "Gaara: nenhum agente", variant: "info" });
    return;
  }
  const id = await context.ui.dialog.select({
    title: "Gaara — agentes (on/off)",
    options: rows.map((row) => ({
      title: `${shortName(row.id)}  ${row.enabled ? "on" : "off"}`,
      value: row.id,
      description: row.id,
    })),
  });
  if (!id) return;
  const enabled = rows.find((row) => row.id === id)?.enabled ?? false;
  const verb = enabled ? "disable" : "enable";
  const confirmed = await context.ui.dialog.confirm({
    title: "Gaara",
    message: `${enabled ? "Desabilitar" : "Habilitar"} ${id}?`,
  });
  if (!confirmed) return;
  const runner = runnerCommand();
  if (!runner) {
    context.ui.toast.show({
      message: "Gaara runner missing — run `gaara plugin install`",
      variant: "error",
    });
    return;
  }
  const args = [...runner.slice(1), "agent", verb, id, "--apply", "--yes"];
  const result = spawnSync(runner[0], args, { encoding: "utf8" });
  const good = result.status === 0;
  const detail = (good ? result.stdout : result.stderr || result.stdout || "").trim();
  context.ui.toast.show({
    title: good ? "Gaara" : "Gaara error",
    message: detail ? detail.split("\n").slice(-1)[0].slice(0, 160) : verb,
    variant: good ? "success" : "error",
  });
  if (good) await refresh();
};
```

- [ ] **Step 3: Register the command** (after `gaara.manager`)

```tsx
{
  id: "gaara.agents",
  title: "Gaara: ligar/desligar agentes",
  group: "Gaara",
  slash: { name: "gaara_agents" },
  palette: true,
  run: listAgents,
},
```

- [ ] **Step 4: Verify load + registration**

Run:
```bash
node --test src/gaara/plugin/opencode/agents.test.mjs
.venv/bin/gaara plugin install --host opencode | tail -1
grep -oE 'name: "gaara_[a-z]+"' ~/.local/state/gaara/host/opencode/plugins/gaara-panel/tui.tsx
timeout 12 script -qec "opencode --standalone" /tmp/opencode/agents-tty.log >/dev/null 2>&1; echo "rc=$?"
grep -iE "failed to load plugin.*gaara-panel|Transform failed|Unexpected token" ~/.local/share/opencode/log/opencode.log | tail -2; echo "(empty = ok)"
```
Expected: node PASS; managed file lists `gaara_agents`; no load error. (Dialog render only verifiable in the real TUI.)

- [ ] **Step 5: Commit**

```bash
git add src/gaara/plugin/opencode/tui.tsx
git commit -m "feat(plugin): /gaara_agents (list all agents, toggle enable/disable)"
```

---

### Task 4: Documentation

**Files:**
- Modify: `README.md` (the `## OpenCode shortcuts` bash block)
- Modify: `docs/USAGE.md` (slash list; `list --json`; `agent enable/disable --apply`)

**Interfaces:** none (prose).

- [ ] **Step 1: `README.md`** — add inside the shortcuts block, after `/gaara_manager`:

```bash
/gaara_agents     # list every GAARA agent (on/off) and enable/disable it (applies to the host)
```

- [ ] **Step 2: `docs/USAGE.md`** — add `/gaara_agents` to the slash list, and note the flags:

```markdown
| `list [--json]` | list components as a table, or as JSON with `--json` |
| `agent enable ID [--apply]` | audit + enable; `--apply` also materializes to the host |
| `agent disable ID [--apply]` | disable; `--apply` also removes it from the host |
```

- [ ] **Step 3: Verify fences balance**

Run: `grep -c '^```' README.md docs/USAGE.md`
Expected: even counts.

- [ ] **Step 4: Commit**

```bash
git add README.md docs/USAGE.md docs/planning/2026-12-11-gaara-agents-toggle-design.md docs/planning/2026-12-11-gaara-agents-toggle-plan.md
git commit -m "docs: document /gaara_agents and list --json / enable-disable --apply"
```

---

## Final Gate

Run:
```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -o addopts="" -q
node --test src/gaara/plugin/opencode/agents.test.mjs
```
Expected: ruff clean; full pytest green; node tests pass. Then `git push origin main`.
