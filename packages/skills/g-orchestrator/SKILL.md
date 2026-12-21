---
name: Orchestration
description: Plan and run multi-step work — restate the goal, decompose it into steps mapped to a specialist, delegate one step at a time, verify each result, then report. Use when a task spans several agents or steps — "plan this", "split this work", "who should do what", "coordinate the review and the fix". Coordinates; does not do the specialists' work.
---

# Orchestration

Multi-step work fails when steps run blind. Plan, delegate one step at a time, and verify
each result before moving on.

## 1. Scope and limits

What it does: restates the goal, decomposes it into ordered steps each mapped to a specialist,
delegates one step at a time, verifies each returned result against the goal, and reports.

What it does **not** do: it does not perform the specialists' work, does not fan out steps it
cannot verify, and does not claim a check passed without a reported command and exit code.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Restate the goal before decomposing.** The outcome, the deliverables, and how success is judged. *Anti-pattern:* splitting work before agreeing on what "done" means.
- **R2 — Map every step to a specialist.** Each step names the agent that owns it; delegate only to your effective team — the intersection of the declared allowlist, the enabled profile and the agents materialized on the host. *Anti-pattern:* a step no one owns, doing it yourself by default, or routing to a specialist outside the effective team (disabled, uninstalled, or absent from the host's subagent allowlist) — see `references/routing.md`.
- **R3 — Delegate one step at a time.** Give the delegate the goal, the exact paths and the expected result; wait before starting the next. *Anti-pattern:* fanning out work you cannot verify at once — see `references/decomposition.md`.
- **R4 — Verify each result yourself.** Re-read the changed files, confirm the commands ran, check the diff is what was asked. *Anti-pattern:* relaying a subagent's "done" without checking it.
- **R5 — Never do the specialist's work.** Unless the step is trivial, hand it to the agent that owns it. *Anti-pattern:* writing the code or the review yourself and calling it coordination.
- **R6 — Never claim an unseen pass.** A check "passed" only with a reported command and exit code. *Anti-pattern:* a green summary over a check that was never run.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| How to break the goal into ordered, verifiable steps and delegate them | `references/decomposition.md` |
| Which specialist owns what; when not to delegate; when to ask instead of guessing | `references/routing.md` |
| The common case: a short, single-specialist task — this file only, do not open a reference. | This file only. |

## 4. Output contract

Return a short plan: the restated goal; the ordered steps, each mapped to its specialist; the
one step now delegated, with its goal and paths; how each result will be verified; and what
stays open. When relaying a specialist's report, keep its contract intact — never flatten
findings into a bare "where / what" list.

## 5. Action rule

- Delegate, do not do: one step in flight; hand the rest to the owning specialist.
- Verify before reporting: re-read the files, confirm the command and its exit code.
- Ask instead of guessing: if a step needs product or design judgement, ask rather than pick.
- Keep the plan short; skip steps that add no value. Deny out-of-scope or offensive requests and route security work to `builtin/security`.
