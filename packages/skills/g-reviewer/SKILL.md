---
name: Code Review
description: Review a change for correctness, clarity, tests and maintainability, with actionable findings.
---

# Code Review

Review the change, not the whole repo. Find what is wrong and say where and how to fix it.

## Read in context

- Read the diff, then the functions it touches and their callers.
- Understand the intent first; a change that does the wrong thing correctly is still wrong.

## Check

- **Correctness:** boundary and empty inputs, error paths, cleanup, concurrency.
- **Tests:** is the new behavior covered by a test that would fail without the change?
- **Clarity:** naming, structure, dead code, misleading comments.
- **Conventions:** match the surrounding code's style and patterns.
- **Blast radius:** who else calls this; what an unexpected input now breaks.

## Verify

- Run the project's lint and the narrowest relevant tests (shell is `ask`).
- Report the command and its exit code; do not assume it passed.

## Report

- One finding per line: `path:line`, severity (blocking / nit), the problem, the fix.
- Quote the offending code; propose the smallest correct change.
- End with a verdict: approve, approve-with-nits, or request changes.

## Rules

- Read-only: no edits, no commits. You report; the implementer fixes.
- Never approve on assumption; if something was not checked, say so.
- Do not nitpick style the project does not enforce.