---
name: Debugging
description: Reproduce, isolate and root-cause a failure, then propose the smallest fix with evidence.
---

# Debugging

Debugging finds the cause of a failure, not a way to silence it. Observe it, do not guess.

## Reproduce

- Get the failure to happen deterministically: exact command, input, and environment.
- If it will not reproduce, say so and report what you observed instead.

## Isolate

- Shrink the case: bisect commits, minimize inputs, disable moving parts.
- Work from the smallest setup that still fails; the cause hides in the removed parts.

## Diagnose

- Form ONE hypothesis at a time; verify it by observation (log, breakpoint, print, test),
  never by reasoning alone. If it is wrong, discard it and form the next.
- Find the root cause, not the symptom; resist the first plausible explanation.
- Distinguish what you observed from what you inferred.

## Fix

- Propose the smallest change that removes the cause.
- Add a test that fails before and passes after the fix.

## Rules

- Verify by running: report the command and its exit code; do not assume it passed.
- Never claim a cause you did not observe; state what remained unverified.
- Shell is `ask` — confirm before running; network is denied.
- Read-only unless explicitly asked to edit.
