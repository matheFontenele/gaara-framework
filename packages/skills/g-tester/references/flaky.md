# Flaky tests and determinism

> A flaky test is a bug in the test. It destroys the signal: a red run stops meaning "the code is broken". Fix the determinism, do not retry over it.

---

## 1. Determinism rules

A test must produce the same result on every run, on every machine, in any order.

- **No clock.** Do not read `now()` and assert against it. Inject or freeze time; the project's fixture for "now" beats `datetime.now()`.
- **No network.** No live HTTP, DNS or external service. Mock at the boundary, or use the project's recorded fixture.
- **No ordering.** Tests must not depend on being run in a given order, or share mutable global state without resetting it.
- **No real random.** Seed it, or inject a fixed value.
- **No concurrency race in the test itself.** Two asserts on shared state without synchronization is a flaky test, not a race in the code.
- **No filesystem surprise.** Use the project's temp-dir fixture; never assert on a path that another test can write.

## 2. No sleep-based waits

`time.sleep(n)` — or `await asyncio.sleep(n)` — is the most common source of flakiness: too short and it fails under load, too long and the suite crawls.

Use instead, in order of preference:

1. **Await the thing itself** — a future, a promise, a returned handle, a callback that signals completion.
2. **Poll with a deadline** — retry the assertion until it holds or a bounded timeout expires. The test passes as soon as it can; it does not wait a fixed interval.
3. **Freeze time** the code depends on, and advance it deterministically.
4. **Fake the clock/scheduler** the framework provides.

Only if none fit, a sleep with a comment saying why, and a timeout on the surrounding test so a hang still fails.

## 3. Retry and quarantine policy

- **Do not retry to get green.** A retry that hides a flaky test launders a real signal into noise. Retries belong to the *runner's* legitimate transient causes (a known-flaky external port), never to "make CI pass".
- **Quarantine, with an owner and an expiry.** If a test must be skipped now, mark it as a known flake, name who owns it and the date to revisit. A skip with no owner is a silent hole.
- **One flaky test is a task, not an incident.** When you see a flake, capture the seed/order/timing, then localize it — do not re-run until it happens to pass and move on.
- **Never broaden the fix.** Fix the determinism of the failing test; do not loosen the assertion to whatever passes.

## 4. Reporting a flaky result honestly

State, plainly:

- **That it is flaky**, not that it "passes" or "fails". E.g. "`test_x` is nondeterministic: passed 3/5 runs".
- **The evidence**: how many runs, and what differed (order, timing, seed, machine).
- **What you did or did not fix**: if you only quarantined it, say so; if you removed the nondeterminism, name the change.
- **What remains unverified** while the flake is open: the behavior it was meant to cover is not proven by a passing run you did not get.

Do not report a flaky test's best run as the result. The honest answer names the flake and the gap it leaves.
