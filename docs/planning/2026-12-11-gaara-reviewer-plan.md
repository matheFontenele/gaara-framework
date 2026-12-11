# Reviewer agent + code-review skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `builtin/reviewer` subagent (independent code review) and a `builtin/code-review` skill to the starter pack, wired into routing and the frozen digest vector.

**Architecture:** Pure pack content (no adapter change): new agent + skill packages, orchestrator routing, starter profile, and the frozen builtin digest vector. `shell: ask` is not emitted to the host, so the reviewer inherits the host shell default like the other agents.

**Tech Stack:** Python 3.12, pydantic, Typer; pytest; YAML packages.

**Spec:** `docs/planning/2026-12-11-gaara-reviewer-design.md`

## Global Constraints

- `tags` must be official (`coding`, `quality`); `accepted_skill_tags` may include `review`.
- `packages/builtin-digests.json` must list exactly the starter set (12 → 14 entries).
- `packages/profiles/starter.yaml` is schema-validated (`ProfileModel`) and every referenced id is `builtin/*`.
- `GAARA_PACKAGES_HOME` gates builtin discovery.
- `ruff check .` clean and full `pytest` green before each commit.

## Review Focus

- New packages must pass `manifest.load_agent`/`load_skill` strict validators — test via `test_starter_pack`.
- `builtin-digests.json` and `EXPECTED_IDS` must match exactly the starter set (14) — test it.
- Editing `orchestrator/agent.yaml` must update its recorded digest — covered by the digest test.
- Starter profile must reference exactly the enabled agents/skills with the reviewer→code-review assignment — test it.
- No adapter artifact change: reviewer's `shell: ask` must not appear in any host file (we don't emit shell) — no test needed beyond existing adapter suite staying green.

---

### Task 1: Reviewer agent + code-review skill + pack wiring

**Files:**
- Create: `packages/agents/reviewer/agent.yaml`, `packages/agents/reviewer/PROMPT.md`
- Create: `packages/skills/code-review/skill.yaml`, `packages/skills/code-review/SKILL.md`
- Modify: `packages/agents/orchestrator/agent.yaml` (routing)
- Modify: `packages/profiles/starter.yaml`
- Modify: `packages/builtin-digests.json`, `tests/integration/test_builtin_digests.py`, `tests/integration/test_starter_pack.py`

**Interfaces:**
- Produces: `builtin/reviewer` (agent), `builtin/code-review` (skill), discoverable with `GAARA_PACKAGES_HOME=<repo>/packages`.

- [ ] **Step 1: Create `packages/agents/reviewer/agent.yaml`**

```yaml
schema_version: 1
id: builtin/reviewer
name: Reviewer
description: Reviews code changes for correctness, clarity, tests and maintainability; read-only apart from running checks.
mode: subagent
model: 9router/Alucom
tags: [coding, quality]
accepted_skill_tags: [review, coding, quality]
capabilities: [read, shell]
permissions:
  shell: ask
  network: deny
```

- [ ] **Step 2: Create `packages/agents/reviewer/PROMPT.md`**

Reviewer prompt in the style of the other agents: role (independent review of a diff/PR),
what to check (correctness, edge cases, error handling, clarity, naming, test coverage,
matching conventions), rules (don't rewrite the code — report findings; run lint/tests to
verify but treat shell as `ask`; cite file:line; distinguish blocking vs nit), and output
(ordered findings, each with file:line, severity, and the concrete fix).

- [ ] **Step 3: Create `packages/skills/code-review/skill.yaml`**

```yaml
schema_version: 1
id: builtin/code-review
name: Code Review
description: Review a change for correctness, clarity, tests and maintainability, with actionable findings.
tags: [coding, quality]
entrypoint: SKILL.md
```

- [ ] **Step 4: Create `packages/skills/code-review/SKILL.md`**

Frontmatter (`name:`/`description:`) + body: how to review (read the change in context,
check the tests, verify claims by running lint/tests, separate blocking from nits, cite
file:line, propose the smallest fix). Mirror the tone of `packages/skills/verification/SKILL.md`.

- [ ] **Step 5: Add the reviewer to orchestrator routing**

In `packages/agents/orchestrator/agent.yaml`, append `- builtin/reviewer` to
`routing.delegates_to`.

- [ ] **Step 6: Update `packages/profiles/starter.yaml`**

Add `builtin/reviewer: {enabled: true}` under `agents`, `builtin/code-review: {enabled: true}`
under `skills`, and `builtin/reviewer: {skills: [builtin/code-review]}` under `assignments`.

- [ ] **Step 7: Update `EXPECTED_IDS` in `tests/integration/test_builtin_digests.py`**

Add `"builtin/reviewer"` and `"builtin/code-review"`.

- [ ] **Step 8: Update `tests/integration/test_starter_pack.py`**

- `AGENT_SLUGS` += `"reviewer"` (now 7).
- `SKILL_SLUGS` += `"code-review"` (now 6 owned).
- `MANDATORY_ASSIGNMENTS["builtin/reviewer"] = ["builtin/code-review"]`.
- Assertions: `len(AGENT_SLUGS) == 7`, `len(SKILL_SLUGS) == 6`, `len(profile.skills) == 7`.

- [ ] **Step 9: Regenerate `packages/builtin-digests.json`**

```bash
.venv/bin/python - <<'PY'
import json, os
from pathlib import Path
os.environ["GAARA_PACKAGES_HOME"] = str(Path("packages").resolve())
from gaara import discovery
from gaara.paths import Paths
from gaara.store import snapshot
paths = Paths.resolve()
data = {c.id: snapshot(c.source_path, paths).digest for c in discovery.discover(paths).candidates}
Path("packages/builtin-digests.json").write_text(
    json.dumps(dict(sorted(data.items())), indent=2) + "\n", encoding="utf-8"
)
print(len(data), "components")
PY
```
Verify 14 entries and that `builtin/orchestrator` changed.

- [ ] **Step 10: Run the pack tests**

Run: `pytest tests/integration/test_starter_pack.py tests/integration/test_builtin_digests.py -v`
Expected: PASS.

- [ ] **Step 11: Commit**

```bash
git add packages/agents/reviewer packages/skills/code-review packages/agents/orchestrator/agent.yaml packages/profiles/starter.yaml packages/builtin-digests.json tests/integration/test_builtin_digests.py tests/integration/test_starter_pack.py
git commit -m "feat(pack): add builtin/reviewer agent + code-review skill; route from orchestrator"
```

---

### Task 2: Documentation

**Files:**
- Modify: `README.md` (pack count 6+6 → 7+7)
- Modify: `docs/ROADMAP.md` (agents 6→7, owned skills 5→6, builtins 12→14, associations)

**Interfaces:** none (prose).

- [ ] **Step 1: `README.md`** — update both count mentions to `7 agents + 7 skills`.

- [ ] **Step 2: `docs/ROADMAP.md`** — `6 agentes`→`7 agentes` (`orchestrator` + 6 subagents),
  owned skills list add `code-review`, `dos 12 builtins`→`dos 14 builtins`, and the starter
  profile associations add `reviewer→code-review`.

- [ ] **Step 3: Commit**

```bash
git add README.md docs/ROADMAP.md docs/planning/2026-12-11-gaara-reviewer-design.md docs/planning/2026-12-11-gaara-reviewer-plan.md
git commit -m "docs: roster and roadmap for reviewer + code-review"
```

---

### Task 3: Enable + install in the user's environment (confirm before running)

- [ ] **Step 1: Confirm with the user** (mutates the real profile + host).

- [ ] **Step 2: Run** (only after confirmation)

```bash
export GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages
gaara agent enable builtin/reviewer --yes --apply
gaara agent skills add builtin/reviewer builtin/code-review --apply --yes
gaara list | grep -iE 'reviewer|code-review'
```
Expected: reviewer enabled; code-review installed; host `~/.config/opencode/agents/gaara-reviewer.md`
exists.

---

## Final Gate

```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -o addopts="" -q
node --test src/gaara/plugin/opencode/agents.test.mjs
```
Expected: ruff clean; full pytest green; node tests pass. Then `git push origin main`.