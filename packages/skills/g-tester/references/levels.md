# Test levels

> The smallest level that proves the behavior wins. A bigger test is not a better test — it is a slower, more fragile one that fails for reasons unrelated to the change.

---

## 1. The matrix

| Level | Proves | Cost | Fails because of | Use when |
|---|---|---|---|---|
| **Unit** | One function/class behaves per its contract in isolation | Milliseconds; cheap to write and run | A change in that unit's logic | The behavior is pure logic: parsing, mapping, a branch, an arithmetic edge case |
| **Integration** | Two or more real parts work together — module + DB, handler + middleware, client + server | Seconds; needs fixtures, sometimes a container | A wrong assumption at a seam (a real schema, a real serialization) | The claim is about how parts connect, or a boundary the unit test mocks away |
| **End-to-end** | The whole system satisfies a user-visible outcome | Minutes; flaky, needs a running environment | Environment, timing, or a cross-service hole | The claim is the user-visible outcome itself, and no lower level can prove it |

Cheapest test that still **fails when the behavior breaks** — and nothing more.

---

## 2. Choosing the level

Ask in order, stop at the first that holds:

1. **Can a unit test fail when this behavior breaks?** If yes, write the unit test.
2. **Does the behavior only exist at a seam** (a real query, a real HTTP round trip, a real file)? Then integration.
3. **Is the claim itself about the assembled system** (a route serves, a flow completes)? Then e2e — and only then.

Signals you picked too high: the test spends most of its time starting infrastructure; the assertion is about a unit but the setup is the whole app. Signals you picked too low: the test mocks the very seam that can break.

---

## 3. What NOT to test

- **The framework or the standard library.** Do not assert that `sorted()` sorts or that the ORM saves. Test *your* logic.
- **Trivial accessors and constants.** A getter that returns a field, or a test that restates a literal, is noise.
- **Implementation detail.** Which private method ran, how many times a dependency was called — unless the call count *is* the contract (a cache hit, an idempotent retry).
- **Generated or vendored code.** If it is not yours, its correctness is not your test's job.
- **The same path at two levels.** If a unit test covers a branch, do not re-cover it in e2e "for safety" — cover the seam instead.

---

## 4. One runnable check

For non-trivial logic, the floor is **one runnable check**: an assert-based self-check or one small test file beside the existing tests. Trivial one-liners need none. The check must fail (or error) when the behavior regresses — a test that passes against the buggy version proves nothing. If you cannot make it fail on the old code, it is not a regression test.

---

## 5. Cost is real

A slow or flaky test is a tax on everyone who runs the suite. Prefer the level that runs in milliseconds; move a genuinely expensive path behind the project's existing slow markers rather than deleting it. When a test is expensive *and* fragile *and* covers what a unit test could, that is a level mistake, not a tooling problem.
