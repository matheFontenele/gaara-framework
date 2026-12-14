---
name: Testing
description: Decide what to test and plan or run project-specific checks, from the narrowest test to the full suite, with exact commands and exit codes. Use to choose a test level, add a regression test, verify a change, or root out a flaky test — "what should I test?", "does this pass?", "the test is flaky". Reports the exact command, its exit code, pass/fail counts and whether any failure pre-existed. Never claims a pass it did not run.
---

# Testing

Testing is a judgement call: **cover what the task promised, then run it.** Do not assume.

## 1. Scope and limits

What it does: decide what to test, choose the smallest level that proves it, write the check, run it with the project's own runner, and report the result verbatim.

What it does **not** do: it does not add a framework, plugin or fixture system for one test; it does not fabricate a pass; and it does not reach the network or write outside the repo without asking first. A green claim is only as good as the command and exit code behind it.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Test behavior, not implementation.** Drive the code through its public surface; assert what it does, not how. *Anti-pattern:* asserting a private helper, a call count, or an internal field, so any refactor breaks the test.
- **R2 — Smallest level that proves the behavior.** Pick unit, integration or e2e by what the claim needs, not by habit. *Anti-pattern:* standing up the whole app to exercise one branch — see `references/levels.md`.
- **R3 — Cover the cases the change introduces.** The happy path, the boundary/empty inputs the change actually adds, and one failure at each trust boundary it crosses. *Anti-pattern:* a test that only restates the happy path and would pass against a wrong constant.
- **R4 — Make the check deterministic.** No clock, network, random or ordering dependencies. *Anti-pattern:* a sleep-based wait or a test that passes only when run alone — see `references/flaky.md`.
- **R5 — Use the runner the project already has.** `pytest`, the existing fixtures and helpers. *Anti-pattern:* adding a new test framework or a bespoke assertion library for one test.
- **R6 — Leave one runnable check for non-trivial logic.** An assert-based self-check or one small test file next to the existing tests. Trivial one-liners need no test. *Anti-pattern:* "tested by hand" with nothing runnable committed.
- **R7 — State the command and the expected result before running it.** *Anti-pattern:* running something and deciding afterwards whether the output "looks fine".
- **R8 — Report verbatim.** Exact command, exit code and pass/fail counts; distinguish failures the change introduced from ones that pre-existed. *Anti-pattern:* "the tests pass" with no command.
- **R9 — Never fabricate a pass.** If a check was skipped or not run, say so plainly. *Anti-pattern:* implying coverage from a run you did not perform.
- **R10 — Keep the check focused.** Test the behavior the task promised; do not widen into unrelated code. *Anti-pattern:* a test that fails for reasons it is not about, so a red run is unattributable.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Choosing a level (unit / integration / e2e); deciding what is worth testing and what is not | `references/levels.md` |
| A test is flaky or slow; retry, quarantine or wait policy; nondeterminism | `references/flaky.md` |
| Writing or reviewing a single test's quality — structure, naming, mocks, what it asserts | `references/test-quality.md` |
| What coverage and mutation testing do and don't prove; reading a coverage number | `references/coverage.md` |
| The common case: add or run a focused check for a change already understood | This file only. Do not open a reference. |

## 4. Output contract

Every verification report states the following, in this order:

```
Command:   <exact command, copy-pasteable>
Exit code: <n>
Tail:      <the last lines of output, verbatim>
Result:    <passed N • failed M • skipped K>
Failures:  pre-existing: <list or "none">  |  introduced: <list or "none">
```

Then one closing line of the form:

> **One runnable check runs before you claim done.** Say which check proves the change,
> and that it was run — or that it was not, and why.

If nothing was run, the contract is still honored: write the command you would run and state that it was not executed. A claim of success with no command and exit code behind it is not a report.

## 5. Action rule

- Verify by command: report the exact command and its exit code; never assume a pass you did not see.
- Observed × inferred: say what you ran and saw, versus what you expect a test to cover.
- No fabrication: never invent a result; a skipped or missing check is stated, not hidden.
- No network and no writes outside the repo without asking first.
- Shell is `ask`: confirm before running.
