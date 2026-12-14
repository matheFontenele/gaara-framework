# Regression test

> Lock the fix (R7). The test that **reproduces the bug** — it fails before the fix and passes after — is what stops the failure from coming back. It is also the clearest description of the bug anyone will write.

---

## 1. Fails before, passes after

The test's whole value is that it is red on the un-fixed code.

- **Write it against the bug first.** Run it on the current (broken) code and watch it **fail** with the bug's signature. If it passes already, it does not reproduce the bug — keep minimizing.
- **Then apply the fix** and watch the same test go **green**. No other change to make it pass.
- State both runs in the report: the command, the red run's output, the green run's output (R8).

*Anti-pattern:* a test written *after* the fix that only ever ran green — there is no evidence it reproduces anything.

---

## 2. From the minimized reproduction

Use the **smallest setup that still fails** (R4) — that is the test.

- Cut the input to the one record, the one byte, the one field that triggers it. The irrelevant parts fall away.
- Keep the environment the reproduction needs and nothing more: the pinned seed, the frozen clock, the exact config that fails.
- A minimal repro is readable and fast; the full system's repro is none of those.

*Anti-pattern:* a regression test that stands up the whole app to exercise a two-line parser fix.

---

## 3. Assert the root cause, not the symptom

The test must guard the **behavior that was wrong**, at the level the cause lived (R5).

- Assert the **correct output/state** the caller relies on — not that "no exception was raised" and not the specific internal line that was patched.
- The test should fail again if someone reintroduces the *cause*, not merely if they move the symptom.
- Add a short comment naming the bug it locks, with enough context to know why the case matters.

*Anti-pattern:* asserting `assert result is not None` to cover a fix that changed a wrong computation — a new wrong value still passes.

---

## 4. It documents the bug

The test is the bug's permanent record: title, input, expected behavior.

- **Name it for the bug**, not the fix: `test_empty_body_does_not_crash_parser`, `test_duplicate_delivery_is_idempotent`.
- A reader who never saw the incident understands the failure and the guarantee from the test alone.
- Prevents recurrence: the next change that reintroduces it goes red immediately, with the case in the message.

---

## 5. Fast and deterministic

A regression test that flakes gets quarantined and then forgotten — the opposite of locking the fix.

- No clock, network, random or order dependence (the determinism rules; see the testing skill's flaky reference).
- Runs in the unit suite's timeframe: it exists to run on every change.
- If the bug is genuinely timing/race dependent, drive it deterministically (inject the clock/order) rather than sleep and hope.

*Anti-pattern:* a fix-locking test that needs a live external service — it will be skipped and stop guarding.

---

## 6. Where it goes, how it is named

- **Beside the tests for the code you fixed** — the same module/file as the sibling tests, so the next person finds it.
- **Following the project's test conventions**: the existing runner, fixtures, helpers and naming style.
- **One behavior, one test** — the exact failing case, not a bundle.
- If the project has no test for that area, the regression test is the first one: put it where the project puts tests, not in a new ad-hoc folder.

*Anti-pattern:* a throwaway script outside the test tree that reproduces the bug but never runs again.
