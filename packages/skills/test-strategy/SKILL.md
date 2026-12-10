---
name: Test Strategy
description: Decide what to test, leave one runnable check for new logic, and avoid framework sprawl.
---

# Test Strategy

Testing is a judgement call: cover what the task promised, not every line.

## What to test

- Test behavior through the public surface, not private implementation details.
- Cover the happy path, the edge cases the change actually introduces, and one failure
  mode at each trust boundary (bad input, missing file, denied permission).
- Skip tests that only restate the code or assert a constant.

## One runnable check

- For non-trivial logic, leave exactly one runnable check: an assert-based self-check or
  one small test file next to the existing tests.
- Trivial one-liners need no test.
- Make the check deterministic: no clock, network, or ordering dependencies.

## Avoid sprawl

- Use the runner and fixtures the project already has (`pytest`, existing helpers).
- Do not add a new framework, plugin, or fixture system for one test.
- Keep tests fast; move slow integration paths behind the project's existing markers.

## Report

- Say which tests you added and why, and the command that runs them.
- Report pass/fail counts verbatim; never claim a green run you did not execute.
