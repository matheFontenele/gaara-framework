# Test quality

> The anatomy of a single good test. Level selection and what not to test at all are in `references/levels.md`; determinism is in `references/flaky.md`. This file is the shape of one test that earns its place.

---

## 1. Arrange – Act – Assert

Three parts, in order, visually separated: **arrange** the minimal input, **act** with one call, **assert** the observable result. A blank line between act and assert shows the next reader exactly what is under test.

*Anti-pattern:* a 40-line test that arranges, acts, asserts, acts again, asserts again — you cannot tell which assert covers which behavior.

---

## 2. One behavior, a name that says it

One test proves one thing; if it goes red, one cause is responsible.

- **Name the behavior:** `test_rejects_expired_token`, not `test_handler`, not `test_2`. The name is the spec — a reader knows what passed without opening the body.
- **Split on "and".** `test_parses_and_validates_and_saves` is three tests. Four unrelated asserts in one test hide whether the first two passed.

*Anti-pattern:* four unrelated asserts in one test — a failure on the third hides whether the first two passed.

---

## 3. Fails for the right reason

The test must fail when the **behavior** breaks, and only then.

- **Assert the behavior, not an incidental** — the returned value or visible state, not a log line's wording or a coincidental intermediate.
- **Non-vacuous.** A test that can never fail proves nothing: `assert result == compute(input)` where `result` came from `compute(input)` is a tautology. Check it: revert the change, watch the test go red, restore.
- **A failure message names expected vs actual** so the red run explains itself.

---

## 4. Behavior over implementation

Drive the code through its **public surface**; assert what it does, not how.

- Don't reach into private helpers, internal fields, or the exact ordering of internal calls — any refactor breaks the test while the behavior is unchanged.
- **The one exception:** a call count *is* the contract when counting is the behavior (one DB round-trip for a cache hit, idempotency under duplicate delivery).

*Anti-pattern:* `assert obj._cache == {...}` — couples the test to internals and fails on the next rename.

---

## 5. Minimal mocks and fixtures

- **Mock the boundary, not the code you are testing.** Fake the network, the clock, the external service; let the unit run for real.
- **A mock that hides the seam that can break** proves less than it seems — if the bug lives in the real interaction, the mock makes it pass anyway.
- **Fixtures small and explicit.** A shared 50-line fixture hides what this test depends on; a local three-field setup shows it.

*Anti-pattern:* an over-mocked test asserting a sequence of internal calls — it restates the implementation as a fixture.

---

## 6. No logic in tests

A test is straight-line: build, call, assert. No `if`, no `for`, no expected value re-derived by the same logic.

- A loop or branch means either the test covers several cases (split it) or it reimplements the logic it checks (you are testing the test).
- Use the runner's parameterization for table cases — one row per input, one assert — not a hand-rolled loop.

*Anti-pattern:* `for case in cases: assert f(case) == expected(case)` where `expected` re-derives the answer.

---

## 7. A test documents intent

The test is the executable spec: someone reading it, without the source, understands what the code promises, including the edges. If it needs a comment to say what it asserts, the name or the split is wrong — keep intent in the name and arrangement.

Consolidated anti-patterns: **asserting a constant** the change did not touch; **snapshot overuse** (a whole-object snapshot that fails on every unrelated field, hiding the one that matters); **testing the framework** (that `sorted()` sorts, that the ORM saves — see `references/levels.md`).
