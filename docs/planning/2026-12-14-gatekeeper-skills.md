# Gatekeeper skills depth: g-reviewer, g-tester, g-debugger

> Design + plan for raising the three gatekeeper skills to the `g-security` shape.

## Intent / why

`g-security` already ships a **slim `SKILL.md`** (numbered rules with anti-patterns, an
intent router and an output contract) with the depth in `references/` opened on demand.
`g-reviewer`, `g-tester` and `g-debugger` are still single-file prose: workable for the
common case, but they carry no calibrated severity rubric, no per-change-type checklist,
no test-level matrix, no flaky policy and no hypothesis discipline. This raises the three
to the same shape so each stays usable on its own for the common case and routes to a
reference only for the deep case.

## Goals

- Every gatekeeper `SKILL.md` carries the same five headings: §1 Scope and limits, §2 Rules
  (numbered `R1 —`… with the anti-pattern each prevents), §3 Intent router (situation →
  `references/<file>.md`), §4 Output contract, §5 Action rule.
- Each routes to exactly the references that exist, one per deep situation.
- A hermetic structural test pins the shape and that every routed reference is present.
- `description` is enriched with trigger phrases and identical in `SKILL.md` and `skill.yaml`.
- `builtin-digests.json` is regenerated for each changed `builtin/g-*` key.

## Non-goals

- No `scripts/` in these three (they are judgment skills, not scanners).
- No change to `g-security` or the other six skills.
- No duplication of content between a `SKILL.md` and its references.

## Shared skeleton

```
## 1. Scope and limits
## 2. Rules
## 3. Intent router
## 4. Output contract
## 5. Action rule
```

- §1 — what the skill does / does not do (read-only posture where applicable).
- §2 — numbered rules `R1 —` `R2 —` … each with the anti-pattern it prevents.
- §3 — "open only the reference that matches the task", a short route table; only
  references that exist are listed.
- §4 — the finding/report contract, kept here like `g-security` §6/§8.
- §5 — action rules (read-only / verify-by-command / observed×inferred / no fabrication).

## Reference coverage

| Skill | Reference | Covers |
|---|---|---|
| `g-reviewer` | `severity.md` | severity rubric blocker/major/minor/nit, example each, decision rules, when in doubt, observed vs inferred |
| `g-reviewer` | `checklists.md` | per change type: API/contract, DB/migration, concurrency, input/security boundary, performance, error handling, config; "review the tests, not just the code" |
| `g-tester` | `levels.md` | unit/integration/e2e matrix — what each proves, cost, the smallest level that proves the behavior, what NOT to test |
| `g-tester` | `flaky.md` | determinism, retry/quarantine policy, no sleep-based waits, honest flaky reporting |
| `g-debugger` | `method.md` | hypothesis discipline (one at a time, falsifiable, observe — never reason alone), bisect/minimize, root cause vs symptom, observed×inferred |
| `g-debugger` | `taxonomy.md` | failure classes — build/config, logic, environment, flaky/time, dependency, data — how to localize each |

## Structural test

`tests/integration/test_gatekeeper_skills.py` (hermetic, no host): for each id in `SKILLS`,
read `packages/skills/<id>/SKILL.md` and assert the frontmatter block (`name:`,
`description:`), the five shared headings, `\bR1\b`, and — per `EXPECTED_REFS` — that
`references/<file>` is routed in the text and the file exists. `EXPECTED_REFS` maps all
three skills up front; `SKILLS` grows one task at a time.

## Tasks

1. **g-reviewer** — rewrite `SKILL.md`, enrich `skill.yaml`, add `references/severity.md`
   and `references/checklists.md`, create the structural test with `SKILLS=["g-reviewer"]`,
   write this design doc, regen the `builtin/g-reviewer` digest.
2. **g-tester** — same shape; add `references/levels.md`, `references/flaky.md`; extend
   `SKILLS` to two; regen `builtin/g-tester`.
3. **g-debugger** — same shape; add `references/method.md`, `references/taxonomy.md`;
   extend `SKILLS` to three; regen `builtin/g-debugger`.
4. **docs** — one line in `docs/USAGE.md` noting the three ship `references/` for
   progressive disclosure; regen any drifted digest.

Each task is one commit. No push.
