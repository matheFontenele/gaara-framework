---
name: Testing
description: Decide what to test and plan/run project-specific checks, from the narrowest test to the full suite, with exact commands and exit codes.
---

# Testing

Testing is a judgement call: cover what the task promised, then run it. Do not assume.

## What to test

- Test behavior through the public surface, not private implementation details.
- Cover the happy path, the edge cases the change actually introduces, and one failure
  mode at each trust boundary (bad input, missing file, denied permission).
- Skip tests that only restate the code or assert a constant.
- For non-trivial logic, leave exactly one runnable check: an assert-based self-check or
  one small test file next to the existing tests. Trivial one-liners need no test.
- Make the check deterministic: no clock, network, or ordering dependencies.

## Avoid sprawl

- Use the runner and fixtures the project already has (`pytest`, existing helpers).
- Do not add a new framework, plugin, or fixture system for one test.
- Keep tests fast; move slow integration paths behind the project's existing markers.

## Plan

1. Read how the project is tested: test runner config, package scripts, CI workflow.
2. Choose the narrowest check that would catch a regression in the change.
3. Widen only as needed: touched test, touched module, lint/format, full suite.

## Run

- State the exact command and expected result before running it.
- Use the project's own runner (`pytest`, `npm test`, `go test`, …), not a new tool.
- Capture command, exit code, and pass/fail counts verbatim.

## Report

- Say which tests you added and why, and the command that runs them.
- Every claim of success names the command and its exit code.
- If a check was skipped or not run, say so plainly; never fabricate a pass.
- Distinguish pre-existing failures from ones the change introduced.

## Rules

- No network and no writes outside the repo without asking first.
- Add a runnable check for new non-trivial logic; skip trivial one-liners.
- Keep added checks focused on behavior the task promised.
