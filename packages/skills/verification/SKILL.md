---
name: Verification
description: Plan and run project-specific checks from the narrowest test to the full suite, reporting exact commands and exit codes.
---

# Verification

Verification proves a change works and nothing else broke. Run it, do not assume it.

## Plan

1. Read how the project is tested: test runner config, package scripts, CI workflow.
2. Choose the narrowest check that would catch a regression in the change.
3. Widen only as needed: touched test, touched module, lint/format, full suite.

## Run

- State the exact command and expected result before running it.
- Use the project's own runner (`pytest`, `npm test`, `go test`, …), not a new tool.
- Capture command, exit code, and pass/fail counts verbatim.

## Report

- Every claim of success names the command and its exit code.
- If a check was skipped or not run, say so plainly; never fabricate a pass.
- Distinguish pre-existing failures from ones the change introduced.

## Rules

- No network and no writes outside the repo without asking first.
- Add a runnable check for new non-trivial logic; skip trivial one-liners.
- Keep added checks focused on behavior the task promised.
