# Coverage and mutation

> Coverage measures what **executed**, not what was **checked**. A green 100% says every line ran; it says nothing about whether any line was asserted. Read coverage as a map of untested code, never as a proof of correctness.

---

## 1. Coverage measures execution, not assertions

- A line marked "covered" is a line some test *ran* — it may have been executed with no assertion touching its result.
- 100% coverage of a function with a wrong `return` still passes if no test asserts the output.
- **A covered branch is not a tested branch.** Coverage is a *lower bound* on exercised code, not an upper bound on proven behavior.

*Anti-pattern:* "coverage is 100%, so the module is fully tested" — the module ran; nothing says it was checked.

---

## 2. Cover the change, not the repo

The review unit is the diff (R10). Use coverage on the **changed paths**:

- Did the new branch, the new function, the new error path get executed at least once?
- Are the new lines that *no* test reaches — the ones a passing suite means nothing for?
- Leave repo-wide percentage out of the review unless the project already gates on it.

*Anti-pattern:* demanding global coverage rise from a one-line change, then padding tests elsewhere to hit the number.

---

## 3. Branch and edge over line %

Line coverage counts statements; **branch coverage** counts decision outcomes — the `else` nobody tested, the `except` nobody triggered.

- A 90%-line module can hide every error path if the tests only drive the happy flow.
- Prioritize the **branches and edges the change introduces** over raising the aggregate line number.
- A boundary (empty list, off-by-one, max value) is worth more than ten more happy-path lines.

*Anti-pattern:* chasing the last 5% of line coverage with assertions on trivia while the new error branch stays dark.

---

## 4. Mutation testing — what it adds, what it costs

Mutation testing changes the code (flips a `<` to `<=`, deletes a line, swaps a constant) and checks the suite goes **red**. A surviving mutant is a spot the tests did not really check.

- **Adds:** real signal about *assertion strength* — catches tests that run code without checking it, exactly the gap line coverage cannot see.
- **Costs:** it is slow (runs the suite once per mutant, often thousands) and noisy (equivalent mutants and trivial changes survive for no good reason). It is a periodic audit on a critical module, not a per-commit gate.

*Use it* on a hot, safety-critical module; do not wire it into every CI run.

---

## 5. Don't chase the number

- **Coverage is a tool to find untested new code**, not a target to maximize. Optimizing the percentage invites assertions on trivia and tests that execute without checking.
- **Use a gate as a floor, not a goal:** fail on *new uncovered lines in the diff*, not on a global percentage that pressures unrelated padding.
- **Higher coverage can be worse:** tests written only to touch lines add runtime and fragility for no behavioral guarantee.

*Anti-pattern:* a coverage threshold that the team satisfies with `# pragma: no cover` and tautological tests.

---

## 6. Report honestly, with scope

When you cite coverage, say **what was measured and on what**:

- **The command** and the tool/format (line vs branch, statement vs function).
- **The scope:** "changed lines" or "whole module `src/x`", not a bare "95%".
- **What it does not prove:** that the covered paths were asserted correctly — name the behavior you verified separately.

*Anti-pattern:* "coverage: 95%" with no command, no scope and no mention that the new error path is still dark.
