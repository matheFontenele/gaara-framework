# GAARA manager Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `/gaara_manager` panel flow (agent → Skills | Models) backed by a new `gaara agent model set|reset` CLI that writes a per-agent model override into the active profile and materializes it.

**Architecture:** The CLI gets a `model` sub-app under `agent` that mutates the editable global profile (`_load_editable_profile` + `profiles.save_global`) and, with `--apply`, calls the existing `_apply_to_host`. The panel refactors its current skills flow into `manageSkills(agentId)`, adds a `models` branch that reads the host `model.list`, groups by provider, and shells out through `runner.json`. Reads stay in the host; writes only go through the CLI.

**Tech Stack:** Python 3.12, Typer, Rich, pydantic; OpenCode v2.2.0 TUI plugin (TSX + pure `.mjs` helpers); `node:test`; pytest.

**Spec:** `docs/planning/2026-12-11-gaara-manager-design.md`

## Global Constraints

- Linux only; OpenCode v2.2.0 host.
- Model override value format is `provider/model`, validated by `MODEL_PATTERN = ^[A-Za-z0-9._-]+/[A-Za-z0-9._@:+-]+$`.
- Write profiles only through `profiles.save_global` (atomic + locked). Never edit `agent.yaml` on disk.
- Normal commands never touch host config; host writes go through `_apply_to_host` only.
- Component refs accept exact id or unique short name (`_resolve_component_id` / `registry.match_ref`).
- Exit codes: `EXIT_USAGE = 1`, `EXIT_VALIDATION = 2`, `EXIT_CONFLICT = 5`.
- Panel is read-only when `runner.json` is missing; it never writes host files directly.
- `ruff check .` clean and full `pytest` green before each commit.

## Review Focus

- Model id with special chars (`@`, `:`, `+`, `.`) must pass `MODEL_PATTERN` — test `set` accepts `openai/gpt-4o:mini` style ids.
- Unknown/ambiguous agent short name → `EXIT_USAGE (1)`, no profile write — test it.
- `reset` when no override exists → idempotent, exit 0 — test it.
- `reset`/`set` with `--apply` on a disabled agent must not crash — `--apply` only installs what the profile enables.
- Panel with no models from the host (empty `model.list`) → info toast, no crash — helper returns `[]` and `changeModel` guards it.

---

### Task 1: CLI `agent model set` / `agent model reset`

**Files:**
- Modify: `src/gaara/cli/__init__.py` (imports; `model_app` + `add_typer`; `_agent_model_change`; two commands)
- Test: `tests/integration/test_agent_model_cli.py` (create)

**Interfaces:**
- Consumes: `_resolve_component_id(paths, ref, kind, project_root) -> str`, `_load_editable_profile(paths, name) -> profiles.Profile`, `profiles.save_global(paths, profile) -> None`, `_apply_to_host(paths, project_root, name) -> None`, `_active_name(paths, override)`, `_project_root(project)`, `MODEL_PATTERN`, `EXIT_USAGE`.
- Produces: `_agent_model_change(paths: Paths, agent_ref: str, model: str | None, profile_name: str, project_root: Path | None, *, apply: bool) -> None`; commands `gaara agent model set` and `gaara agent model reset`.

- [ ] **Step 1: Write the failing tests**

```python
"""``gaara agent model set/reset``: per-agent model override in the active profile."""

from __future__ import annotations

import os
from pathlib import Path

from conftest import write_agent
from typer.testing import CliRunner

from gaara import profiles
from gaara.cli import app
from gaara.paths import Paths

runner = CliRunner()
AGENT_SLUG = "pesquisador"
AGENT_ID = f"local/{AGENT_SLUG}"
MODEL = "9router/Alucom"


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


def test_model_set_writes_override(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == MODEL


def test_model_set_keeps_special_chars(paths: Paths) -> None:
    _agent(paths)
    model = "openai/gpt-4o:mini@2024"
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, model])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == model


def test_model_reset_removes_override(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL]).exit_code == 0
    result = runner.invoke(app, ["agent", "model", "reset", AGENT_SLUG])
    assert result.exit_code == 0, result.stdout
    assert AGENT_ID not in profiles.load_global(paths, "default").models


def test_model_reset_absent_is_idempotent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "reset", AGENT_SLUG])
    assert result.exit_code == 0, result.stdout


def test_model_set_unknown_agent(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", "nao-existe", MODEL])
    assert result.exit_code == 1


def test_model_set_invalid_format(paths: Paths) -> None:
    _agent(paths)
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, "sem-barra"])
    assert result.exit_code != 0
    assert "provider/model" in result.stdout


def test_model_set_apply_materializes(paths: Paths) -> None:
    _agent(paths)
    assert runner.invoke(app, ["agent", "enable", AGENT_ID, "--yes"]).exit_code == 0
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL, "--apply"])
    assert result.exit_code == 0, result.stdout
    host = Path(os.environ["GAARA_OPENCODE_CONFIG_HOME"])
    md = host / "agents" / "gaara-local-pesquisador.md"
    assert f"model: {MODEL}" in md.read_text(encoding="utf-8")


def test_model_set_apply_disabled_agent_does_not_crash(paths: Paths) -> None:
    _agent(paths)  # agent is NOT enabled in the profile
    result = runner.invoke(app, ["agent", "model", "set", AGENT_SLUG, MODEL, "--apply"])
    assert result.exit_code == 0, result.stdout
    assert profiles.load_global(paths, "default").models[AGENT_ID] == MODEL
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/integration/test_agent_model_cli.py -v`
Expected: FAIL (no such command `model`).

- [ ] **Step 3: Implement in `src/gaara/cli/__init__.py`**

Add to the models import: `from gaara.models import MODEL_PATTERN, Kind`.

Add next to the other sub-apps (near line 55) and register under `agent`:

```python
model_app = typer.Typer(
    help="Set or reset the model override for an agent (profile-level).", no_args_is_help=True
)
# ... after: agent_app.add_typer(skills_app, name="skills")
agent_app.add_typer(model_app, name="model")
```

Add the shared helper near `_agent_skills_change`:

```python
def _agent_model_change(
    paths: Paths,
    agent_ref: str,
    model: str | None,
    profile_name: str,
    project_root: Path | None,
    *,
    apply: bool,
) -> None:
    """Set (or clear, when ``model`` is None) an agent's model override; ``apply`` installs."""
    agent_id = _resolve_component_id(paths, agent_ref, Kind.agent.value, project_root)
    if model is not None and not MODEL_PATTERN.fullmatch(model):
        console.print(f"[red]invalid model:[/red] {model} (esperado provider/model)")
        raise typer.Exit(EXIT_USAGE)
    profile = _load_editable_profile(paths, profile_name)
    if model is None:
        existed = profile.models.pop(agent_id, None) is not None
        console.print(
            f"[green]reset[/green] {agent_id} → padrão do agent.yaml"
            + ("" if existed else " [dim](não havia override)[/dim]")
        )
    else:
        profile.models[agent_id] = model
        console.print(f"[green]set[/green] {agent_id} → {model}")
    profiles.save_global(paths, profile)
    if apply:
        _apply_to_host(paths, project_root, profile_name)
```

Add the two commands after `agent_skills_remove`:

```python
@model_app.command("set")
def agent_model_set(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    model: str = typer.Argument(..., help="provider/model, e.g. 9router/Alucom."),
    apply: bool = typer.Option(False, "--apply", help="Also install (materialize) now."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Set an agent's model override in the active profile (install with --apply)."""
    paths = _paths()
    _agent_model_change(
        paths, agent, model, _active_name(paths, profile), _project_root(project), apply=apply
    )


@model_app.command("reset")
def agent_model_reset(
    agent: str = typer.Argument(..., help="Agent id or short name, e.g. orchestrator."),
    apply: bool = typer.Option(False, "--apply", help="Also install (materialize) now."),
    profile: str | None = typer.Option(None, "--profile", help="Profile (default: active)."),
    project: str | None = typer.Option(None, help="Project root to include if trusted."),
) -> None:
    """Clear an agent's model override, reverting to its agent.yaml model."""
    paths = _paths()
    _agent_model_change(
        paths, agent, None, _active_name(paths, profile), _project_root(project), apply=apply
    )
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/integration/test_agent_model_cli.py -v`
Expected: PASS (all 8).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/cli/__init__.py tests/integration/test_agent_model_cli.py
git commit -m "feat(cli): agent model set/reset (profile-level override + --apply)"
```

---

### Task 2: `groupModelsByProvider` pure helper

**Files:**
- Modify: `src/gaara/plugin/opencode/agents.mjs`
- Test: `src/gaara/plugin/opencode/agents.test.mjs`

**Interfaces:**
- Consumes: host `model.list` items `{ id?: string, providerID?: string, name?: string }`.
- Produces: `groupModelsByProvider(models) -> Array<{ providerID: string, models: Array<{ id: string, name: string, value: string }> }>` — providers sorted by `providerID`, models sorted by `name`, `value = `${providerID}/${id}``; skips items missing `providerID` or `id`; non-array → `[]`.

- [ ] **Step 1: Write the failing tests** (append to `agents.test.mjs`)

```js
import { groupModelsByProvider } from "./agents.mjs";

test("groupModelsByProvider groups, sorts and builds provider/id values", () => {
  const grouped = groupModelsByProvider([
    { providerID: "9router", id: "Alucom", name: "Alucom" },
    { providerID: "openai", id: "gpt-4o", name: "GPT-4o" },
    { providerID: "9router", id: "lite-models", name: "Lite" },
    { providerID: "9router" }, // missing id -> skipped
    null,
  ]);
  assert.deepEqual(
    grouped.map((group) => group.providerID),
    ["9router", "openai"],
  );
  assert.deepEqual(
    grouped[0].models.map((model) => model.value),
    ["9router/Alucom", "9router/lite-models"],
  );
  assert.equal(grouped[1].models[0].value, "openai/gpt-4o");
});

test("groupModelsByProvider tolerates empty/non-array", () => {
  assert.deepEqual(groupModelsByProvider(undefined), []);
  assert.deepEqual(groupModelsByProvider([]), []);
});
```

- [ ] **Step 2: Run to verify failure**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: FAIL (`groupModelsByProvider is not a function`).

- [ ] **Step 3: Implement `groupModelsByProvider(models)` in `agents.mjs`**

Build a `Map` keyed by `providerID`, skipping entries lacking a string `providerID`/`id`; `value = `${providerID}/${id}``; `name = typeof name === "string" ? name : id`. Return providers sorted by `providerID` via `localeCompare`, each with `models` sorted by `name`.

- [ ] **Step 4: Run to verify pass**

Run: `node --test src/gaara/plugin/opencode/agents.test.mjs`
Expected: PASS (all node tests, count 6 → 8).

- [ ] **Step 5: Commit**

```bash
git add src/gaara/plugin/opencode/agents.mjs src/gaara/plugin/opencode/agents.test.mjs
git commit -m "feat(plugin): groupModelsByProvider helper (models grouped by provider)"
```

---

### Task 3: Panel `/gaara_manager` (agent → Skills | Models)

**Files:**
- Modify: `src/gaara/plugin/opencode/tui.tsx`

**Interfaces:**
- Consumes: `groupModelsByProvider` (from `./agents.mjs`); existing `gaaraAgents`, `runnerCommand`, `refresh`, `context.ui.dialog.select`, `context.data.location.model.sync/list`, `context.data.location.skill.sync/list`, `spawnSync`.
- Produces (internal closures): `manageSkills(agentId: string) -> Promise<void>`; `changeModel(agentId: string) -> Promise<void>`; `manager() -> Promise<void>`; new keymap command `id: "gaara.manager"`, `slash: { name: "gaara_manager" }`.

- [ ] **Step 1: Refactor `manage` into `manageSkills(agentId)`**

Move the body that currently runs after the agent is chosen (assigned/available computation, the skills `dialog.select`, the `runnerCommand` check, the `spawnSync("agent","skills",...)`, toast + `refresh`) into `const manageSkills = async (agentId) => { ... }` (it no longer re-selects the agent; keep `const agent = rows.find(...)` for `assigned`). Reduce `manage` to: list rows → guard empty → `select` agent → `await manageSkills(agentId)`.

- [ ] **Step 2: Add `changeModel(agentId)`**

```tsx
const changeModel = async (agentId) => {
  const runner = runnerCommand();
  if (!runner) {
    context.ui.toast.show({ message: "Gaara runner missing — run `gaara plugin install`", variant: "error" });
    return;
  }
  let models = [];
  try {
    await context.data.location.model.sync?.(location);
    models = context.data.location.model.list(location) ?? [];
  } catch {}
  const grouped = groupModelsByProvider(models);
  if (grouped.length === 0) {
    context.ui.toast.show({ message: "Gaara: no models from host", variant: "info" });
    return;
  }
  const provider = await context.ui.dialog.select({
    title: `Gaara — provider for ${agentId}`,
    options: grouped.map((group) => ({ title: group.providerID, value: group.providerID })),
  });
  if (!provider) return;
  const group = grouped.find((entry) => entry.providerID === provider);
  const choice = await context.ui.dialog.select({
    title: `Gaara — model for ${agentId}`,
    options: [
      ...(group?.models ?? []).map((model) => ({ title: model.name, value: model.value, description: model.id })),
      { title: "reset (host/profile default)", value: "__reset__" },
    ],
  });
  if (!choice) return;
  const args =
    choice === "__reset__"
      ? [...runner.slice(1), "agent", "model", "reset", agentId, "--apply"]
      : [...runner.slice(1), "agent", "model", "set", agentId, choice, "--apply"];
  const result = spawnSync(runner[0], args, { encoding: "utf8" });
  const ok = result.status === 0;
  const detail = (ok ? result.stdout : result.stderr || result.stdout || "").trim();
  context.ui.toast.show({
    title: ok ? "Gaara" : "Gaara error",
    message: detail ? detail.split("\n").slice(-1)[0].slice(0, 160) : "model",
    variant: ok ? "success" : "error",
  });
  if (ok) await refresh();
};
```

- [ ] **Step 3: Add `manager()`**

```tsx
const manager = async () => {
  const rows = gaaraAgents(agentData.list(location) ?? []);
  if (rows.length === 0) {
    context.ui.toast.show({ message: "Gaara: no agents", variant: "warning" });
    return;
  }
  const agentId = await context.ui.dialog.select({
    title: "Gaara — pick an agent",
    options: rows.map((row) => ({ title: row.id, value: row.id, description: row.model })),
  });
  if (!agentId) return;
  const what = await context.ui.dialog.select({
    title: `Gaara — ${agentId}`,
    options: [
      { title: "Skills", value: "skills" },
      { title: "Models", value: "models" },
    ],
  });
  if (what === "skills") await manageSkills(agentId);
  else if (what === "models") await changeModel(agentId);
};
```

- [ ] **Step 4: Import helper + register the command**

Add `groupModelsByProvider` to the existing `./agents.mjs` import. Add a command to the keymap `commands` array (after `gaara.manage`):

```tsx
{
  id: "gaara.manager",
  title: "Gaara: gerenciar skills e modelos",
  group: "Gaara",
  slash: { name: "gaara_manager" },
  palette: true,
  run: manager,
},
```

- [ ] **Step 5: Verify load + registration**

Run:
```bash
node --test src/gaara/plugin/opencode/agents.test.mjs
.venv/bin/gaara plugin install --host opencode | tail -1
grep -oE 'name: "gaara_[a-z]+"' ~/.local/state/gaara/host/opencode/plugins/gaara-panel/tui.tsx
timeout 12 script -qec "opencode --standalone" /tmp/opencode/manager-tty.log >/dev/null 2>&1; echo "rc=$?"
grep -iE "failed to load plugin.*gaara-panel|SyntaxError|Unexpected token" ~/.local/share/opencode/log/opencode.log | tail -2; echo "(empty = ok)"
```
Expected: node tests PASS; managed file lists `gaara_manager`; no load error. (Dialog render only verifiable in the real TUI.)

- [ ] **Step 6: Commit**

```bash
git add src/gaara/plugin/opencode/tui.tsx
git commit -m "feat(plugin): /gaara_manager (agent → skills | models)"
```

---

### Task 4: Documentation

**Files:**
- Modify: `docs/USAGE.md` (slash list + a `agent model` row)
- Modify: `README.md` (the `## OpenCode shortcuts` bash block)

**Interfaces:** none (prose).

- [ ] **Step 1: `README.md`** — add a line inside the `## OpenCode shortcuts` bash block, after `/gaara_manage`:

```bash
/gaara_manager    # pick an agent, then manage its skills or its model (provider → model, or reset)
```

- [ ] **Step 2: `docs/USAGE.md`** — add `/gaara_manager` to the slash-command list and a command row:

```markdown
| `agent model set <agent> <provider/model> [--apply]` | set a profile-level model override; `--apply` installs |
| `agent model reset <agent> [--apply]` | clear the override (back to `agent.yaml` model) |
```

- [ ] **Step 3: Verify fences balance**

Run: `grep -c '^```' README.md docs/USAGE.md`
Expected: even counts (no unclosed fences).

- [ ] **Step 4: Commit**

```bash
git add README.md docs/USAGE.md
git commit -m "docs: document /gaara_manager and agent model set/reset"
```

---

## Final Gate

Run:
```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -o addopts="" -q
node --test src/gaara/plugin/opencode/agents.test.mjs
```
Expected: ruff clean; full pytest green (299 + new tests); node tests pass. Then `git push origin main`.
