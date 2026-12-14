# Reviewing the tests in a change

> R8 says find the test that would fail without the change. This is how: read the tests as a claim about behavior, and judge whether the claim is real. A passing test proves nothing if it could not have failed.

---

## 1. Do they exercise behavior, not implementation?

Drive the code through its **public surface** and assert what it *does*, not how.

- **Green flag:** call the entry point, assert the observable result or state.
- **Red flag:** asserting a private helper, a call count, an internal field, or the order of internal calls — any refactor breaks the test while the behavior is unchanged.
- **Exception:** a call count *is* the contract when counting is the behavior (one DB hit for a cache, one retry on success, idempotency under duplicate delivery).

*Anti-pattern:* `assert obj._cache == {...}` — couples the test to the implementation and breaks on the next refactor.

---

## 2. Would they fail without the change?

The single most useful question. If the test passes against the **old** code, it does not guard the change.

- Read the diff, then ask: with the change reverted, does this test go red? If no, it is a tautology.
- **Tautology smells:** the test asserts a value it just computed from the same code; it asserts a constant the change did not touch; it re-asserts the framework (that `sorted()` sorts).
- The honest check for a regression test is to revert the source hunk, run the test, watch it fail, then restore. If you cannot make it fail on the old code, it is not covering the change.

*Anti-pattern:* `assert result == compute(input)` where `result` came from `compute(input)` — it can never fail.

---

## 3. Do they cover the change — including edge and failure cases?

Match the tests to what the change actually does.

- **Every behavior the change introduces or alters** has a test that fails without it. A new branch with no test is a finding.
- **The boundaries the change adds:** empty, one, many; the off-by-one at the loop edge; the maximum before overflow.
- **One failure at each trust boundary the change crosses:** bad input, missing record, error from a dependency — the path that returns an error, not only the happy path.
- Do **not** demand tests for behavior the change did not touch. Review the diff (R1).

*Anti-pattern:* a single happy-path test for a change that added three branches, so two of them are unguarded.

---

## 4. Determinism and mocks

- **No clock, network, real random, or order dependence.** A test that reads `now()` or hits a live service is flaky by construction, not just sometimes.
- **Mocks are not overspecified.** A mock asserting the *exact* sequence of internal calls makes every refactor a test failure. Mock the boundary (the network, the clock), assert the outcome; only assert call order when the order *is* the contract.
- **A mock that hides the seam that can break** proves less than it appears — if the bug lives in the real interaction, mock it away and the test passes anyway.

*Anti-pattern:* `mock.assert_has_calls([call(a), call(b), call(c)])` over private collaborators — it restates the implementation as a fixture.

---

## 5. Readability and one reason to fail

- **Name says the expected behavior:** `test_rejects_expired_token`, not `test_auth_2`.
- **One behavior per test, one reason to fail.** A red run must point at one cause; a test asserting four unrelated things makes a failure unattributable.
- **A readable failure message** names the expected vs actual so the next reader does not have to open the test.
- A good test **documents intent** — it is the executable spec of the behavior, readable by the next person without the surrounding code.

---

## 6. What NOT to demand

- No tests for trivia: trivial accessors, constants, generated code, the standard library.
- No test "for line coverage" that asserts nothing meaningful.
- No second level re-covering a path an existing test already proves — cover the *seam* instead, the boundary where the two units meet.
- Do not block the change on a test the project's own conventions do not require.
