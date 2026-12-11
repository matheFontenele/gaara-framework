---
name: Orchestration
description: Plan and run multi-step work — restate the goal, decompose into steps, delegate one step at a time, verify each result, then report.
---

# Orchestration

Multi-step work fails when steps run blind. Plan, delegate one step at a time, and verify
each result before moving on.

## Method

1. **Restate the goal** — the outcome, the deliverables, and how success is judged.
2. **Decompose** into ordered steps, each mapped to the specialist that owns it.
3. **Delegate ONE step at a time** — give the delegate the goal, the exact paths, and the
   expected result. Wait for it before starting the next.
4. **Verify each returned result** against the goal: re-read the files it claims to have
   changed, confirm the commands it claims ran, check the diff is what was asked.
5. **Report** what changed, what was verified (command + exit code), and what stays open.

## Rules

- Never do the specialist's work yourself unless it is trivial.
- Never claim a check passed without a reported command and exit code.
- Keep one step in flight; do not fan out work you cannot verify.
