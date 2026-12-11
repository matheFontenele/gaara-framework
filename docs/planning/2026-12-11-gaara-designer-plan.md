# Designer (UI/UX) agent Implementation Plan

**Goal:** Add a `builtin/designer` (UI/UX) subagent to the starter pack, wired into routing
and the frozen digest vector, and apply the external `ui-ux-pro-max` skill (imported as a
**local** skill) to it in the user's environment.

**Architecture:** Pure pack content (no adapter change). The external skill stays out of the
repo: it is imported via `gaara skill add` into the user's GAARA and assigned to the designer.

**Spec:** `docs/planning/2026-12-11-gaara-designer-design.md`

## Global Constraints

- `tags` must be official (`ui-ux`, `design-system`, `accessibility`, `frontend`);
  `accepted_skill_tags` may be the same set.
- `packages/builtin-digests.json` lists exactly the starter set (14 -> 15 entries).
- `packages/profiles/starter.yaml` is schema-validated; every referenced id is `builtin/*`.
- The designer references **no** bundled skill (its skill is `local/ui-ux-pro-max`, outside the pack).
- `GAARA_PACKAGES_HOME` gates builtin discovery.
- `ruff check .` clean and full `pytest` green before each commit.

---

### Task 1: Designer agent + pack wiring

**Files:**
- Create: `packages/agents/designer/agent.yaml`, `packages/agents/designer/PROMPT.md`
- Modify: `packages/agents/orchestrator/agent.yaml` (routing)
- Modify: `packages/profiles/starter.yaml`
- Modify: `packages/builtin-digests.json`, `tests/integration/test_builtin_digests.py`,
  `tests/integration/test_starter_pack.py`

- [ ] **Step 1:** Create `packages/agents/designer/agent.yaml`:
```yaml
schema_version: 1
id: builtin/designer
name: Designer
description: Designs and reviews UI/UX — layout, visual hierarchy, accessibility (WCAG), design systems and flows.
mode: subagent
model: 9router/Orquestrador
tags: [ui-ux, design-system, accessibility, frontend]
accepted_skill_tags: [ui-ux, design-system, accessibility, frontend]
capabilities: [read, shell]
permissions:
  shell: ask
  network: deny
```
- [ ] **Step 2:** Create `PROMPT.md` in the style of the other agents (role: design/build UI;
  checks: layout, hierarchy, spacing, a11y/WCAG, design-system consistency, responsive,
  states; rules: read + shell ask; cite file:line; follow existing design system; read-only for
  review, edits only when asked; output).
- [ ] **Step 3:** Append `- builtin/designer` to `routing.delegates_to` in
  `packages/agents/orchestrator/agent.yaml`.
- [ ] **Step 4:** `packages/profiles/starter.yaml`: add `builtin/designer: {enabled: true}`
  under `agents` (no skill, no assignment).
- [ ] **Step 5:** `EXPECTED_IDS` in `test_builtin_digests.py` += `"builtin/designer"`.
- [ ] **Step 6:** `test_starter_pack.py`: `AGENT_SLUGS` += `"designer"` (now 8);
  assertion `len(AGENT_SLUGS) == 8`; `profile.agents` set includes it.
- [ ] **Step 7:** Regenerate `packages/builtin-digests.json` (expect 15; orchestrator changed).
- [ ] **Step 8:** Run `pytest tests/integration/test_starter_pack.py tests/integration/test_builtin_digests.py -v`.
- [ ] **Step 9:** Commit.

---

### Task 2: Documentation

- [ ] **Step 1:** `README.md` (7 -> 8 agents) and `docs/ROADMAP.md` (7 -> 8 agents, 15 builtins).
- [ ] **Step 2:** Commit.

---

### Task 3: Apply the external skill in the user's environment (confirm before running)

- [ ] **Step 1:** Confirm with user (mutates real profile + host).
- [ ] **Step 2:** Copy `.claude/skills/ui-ux-pro-max` from the cloned repo to
  `~/gaara-skills/ui-ux-pro-max`, add a GAARA `skill.yaml`
  (`local/ui-ux-pro-max`, tags `[ui-ux, design-system, accessibility, frontend]`, entrypoint `SKILL.md`).
- [ ] **Step 3:**
```bash
export GAARA_PACKAGES_HOME=/home/matheus/gaara-frame/packages
gaara agent enable builtin/designer --yes --apply
gaara skill add ~/gaara-skills/ui-ux-pro-max --agent designer --apply --yes
gaara list | grep -iE 'designer|ui-ux'
```
Expected: designer enabled + host `~/.config/opencode/agents/gaara-designer.md` exists;
`local/ui-ux-pro-max` snapshotted, assigned to designer, installed.

---

## Final Gate

```bash
.venv/bin/ruff check .
.venv/bin/python -m pytest -o addopts="" -q
node --test src/gaara/plugin/opencode/agents.test.mjs
```
Then `git push origin main`.
