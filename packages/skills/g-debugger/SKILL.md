---
name: Debugging
description: Reproduce, isolate and root-cause a failure, then propose the smallest fix with evidence. Use when something is broken, a build or test fails, or behavior is unexpected — "why does this fail?", "it works locally but not in CI", "the test is flaky", "trace this bug". Reports the reproduction, the evidence, the root cause, the smallest fix and a regression test, and states what remained unverified. Read-only — propose the smallest fix; the implementer applies it.
---

# Debugging

Debugging finds the **cause** of a failure, not a way to silence it. Observe it; do not guess.

## 1. Scope and limits

What it does: reproduce a failure deterministically, isolate the smallest case that still fails, form and test hypotheses by observation until the root cause is confirmed, then propose the smallest fix with a regression test.

What it does **not** do: it does not change code — it proposes the smallest fix, and the implementer applies it; it does not claim a cause it did not observe. A plausible explanation is a hypothesis, not a finding. Shell is `ask` and network is denied.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Reproduce first.** Get the failure to happen deterministically: the exact command, input and environment. *Anti-pattern:* editing code on a hunch before the failure can be triggered on demand.
- **R2 — One falsifiable hypothesis at a time.** State one cause, and the observation that would prove it false. *Anti-pattern:* holding several theories at once and changing three things so nothing is attributable.
- **R3 — Observe, never reason alone.** Confirm each hypothesis by a log, breakpoint, print, probe or test — read the value, do not infer it. *Anti-pattern:* "it must be X" from reading code only; see `references/method.md`.
- **R4 — Bisect and minimize.** Shrink to the smallest setup that still fails — fewer inputs, fewer parts, fewer commits. *Anti-pattern:* debugging the full system when a two-line repro would isolate it.
- **R5 — Root cause, not symptom.** Follow the failure to its origin; a guard that hides it is not a fix. *Anti-pattern:* adding a null check where the null should never have been produced.
- **R6 — Separate observed from inferred.** Mark what you saw and quoted versus what you deduced. *Anti-pattern:* presenting a likely cause as a confirmed one.
- **R7 — Smallest fix plus a regression test.** The change removes the cause and nothing more; the test fails before the fix and passes after. *Anti-pattern:* a broad rewrite that also happens to fix the bug, or a fix with no test to keep it fixed.
- **R8 — Verify by running.** Report the exact command and its exit code; do not assume it passed. *Anti-pattern:* claiming the fix works without running it.
- **R9 — State what remained unverified.** Name the paths you did not exercise and the confidence you hold. *Anti-pattern:* silence about the gaps, which reads as "fully verified".
- **R10 — Read-only.** Diagnose and propose; do not edit the tree — the implementer applies the fix. *Anti-pattern:* patching symptoms while investigating, which destroys the evidence.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Forming/testing hypotheses, bisecting, telling root cause from symptom, observed vs inferred | `references/method.md` |
| Classifying where the failure comes from — build/config, logic, environment, flaky/time, dependency, data — and how to localize each | `references/taxonomy.md` |
| How to observe: where to probe, keeping behavior unchanged, temporary scaffolding to remove | `references/instrumentation.md` |
| Writing the test that locks the fix — fails before, passes after | `references/regression-test.md` |
| The common case: a small failure already isolated, with an obvious next probe | This file only. Do not open a reference. |

## 4. Output contract

Report in this order:

```
Reproduction:  exact command + input + environment that fails, and how often it fails
Evidence:      the observed output (log line, stack trace, probe value), quoted
Root cause:    the failing mechanism, traced to its origin — with the observation that confirms it
Smallest fix:  the minimal change that removes the cause
Regression test: the test that fails before the fix and passes after
Unverified:    what was not exercised, and the confidence left
```

Keep root cause and fix distinct: the cause is a fact about the code, the fix is a proposal. If the cause is inferential rather than observed, say so and name the missing observation.

## 5. Action rule

- Verify by running: report the exact command and its exit code; never assume a pass you did not see.
- Observed × inferred: quote the evidence; label reasoning as reasoning.
- No fabrication: a cause you did not observe is a hypothesis — say which, and what would confirm it.
- Read-only: propose the fix; do not patch symptoms while diagnosing.
- Shell is `ask`: confirm before running; network is denied.
