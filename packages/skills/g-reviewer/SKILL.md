---
name: Code Review
description: Review a change for correctness, clarity, tests and maintainability, with actionable findings. Use to review a diff, PR or patch — correctness and edge cases, error handling, test coverage, naming, conventions and blast radius. Reports each finding as path:line with a severity, the smallest fix and a confidence, and ends with an approve / approve-with-nits / request-changes verdict. Read-only apart from running lint and tests.
---

# Code Review

Review **the change, not the whole repo**. Find what is wrong and say where and how to fix it. You report; the implementer fixes.

## 1. Scope and limits

What it does: inspect a diff or patch in context, judge correctness, tests, clarity, conventions and blast radius, and return ordered findings with a verdict.

What it does **not** do: it does not edit, refactor or commit — read-only apart from running the project's lint and the narrowest relevant tests. It does not review unrequested code, and it does not block on style the project does not enforce. A finding is a claim about the change, not a redesign of the codebase.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Review the diff, not the repo.** The unit of review is the change under discussion. *Anti-pattern:* "while you're here" refactors, unrelated nits, and comments on lines the change did not touch.
- **R2 — Read in context.** Read the diff, then the functions it touches and their callers, and understand the intent first. *Anti-pattern:* judging a hunk in isolation — a change that is correct by itself but breaks or contradicts a caller that was not read.
- **R3 — Smallest correct fix.** For each problem, propose the minimal change that fixes it. *Anti-pattern:* rewriting the module, restyling the file, or trading a two-line bug for a refactor.
- **R4 — Verify by running.** Run the project's lint and the narrowest relevant tests yourself; report the exact command and its exit code. *Anti-pattern:* "the tests probably pass" — approving on assumption.
- **R5 — One finding per fact, at `path:line`.** Quote the offending line; state the problem, why it matters, and the fix. *Anti-pattern:* vague advice ("improve error handling") with no location and no concrete change.
- **R6 — Separate observed from inferred.** Mark what you read in the code versus what you reason about it; a suspicion is not a fact. *Anti-pattern:* presenting a guess about runtime behavior as if it were observed, or asserting a call path you never traced.
- **R7 — Calibrate severity.** Use the rubric (blocker / major / minor / nit) and say why the level holds. *Anti-pattern:* calling a naming nit a blocker, or burying a real bug under a pile of preferences — see `references/severity.md`.
- **R8 — Review the tests, not just the code.** For new behavior, ask whether a test would fail without the change. *Anti-pattern:* approving a behavior change that ships with no test that exercises it.
- **R9 — Don't enforce unconfigured style.** Match the conventions the project already applies; leave the rest alone. *Anti-pattern:* imposing a personal format the linter and reviewers do not require.
- **R10 — Read-only.** No edits and no commits in the reviewed tree. *Anti-pattern:* "fixing" the change while reviewing it, which hides the defect and destroys the review record.

## 3. Intent router

Open **only** the reference that matches the task — not all of them.

| Situation | Reference |
|---|---|
| Deciding how severe a finding is; blocker vs major vs minor vs nit; when in doubt | `references/severity.md` |
| Reviewing a specific kind of change — API/contract, migration, concurrency, input/security boundary, performance, error handling, config | `references/checklists.md` |
| Writing the finding/verdict: phrasing, worked examples, ordering, tone | `references/report-templates.md` |
| Reviewing the tests in a change — behavior vs implementation, tautology, edge/failure cases | `references/tests-review.md` |
| The common case: a small, self-contained diff with an obvious shape | This file only. Do not open a reference. |

## 4. Output contract

Give each finding in this shape, one per fact:

```
path:line — <severity: blocker | major | minor | nit>
Problem:      what is wrong, quoting the offending line
Why it matters: the concrete consequence (bug, data loss, broken caller, missing coverage)
Smallest fix: the minimal change that resolves it
Confidence:   high | medium | low — and what is missing to confirm
```

Order by severity, then by confidence. Keep nits together at the end. End with one verdict line:

- **approve** — no findings, or only nits you would not require.
- **approve-with-nits** — the change is correct; the nits are optional.
- **request-changes** — at least one blocker or major finding; state them first.

If a thing was not checked, say so under a short **Not checked** line rather than implying it passed.

## 5. Action rule

- Read-only: never edit the reviewed tree. You report; the implementer fixes.
- Verify by command: report the exact command and its exit code; never assume a pass you did not see.
- Observed × inferred: quote the code you read; label reasoning as reasoning.
- No fabrication: zero findings is a valid result — say what was reviewed and what that means. Never invent a finding to fill a report.
- Shell is `ask`: confirm before running; network is denied.
