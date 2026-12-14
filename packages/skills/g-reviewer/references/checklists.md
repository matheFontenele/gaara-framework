# Review checklists by change type

> Open the checklist that matches the change. Run the whole list for its type, then stop — nothing here licenses reviewing unrelated code.

**Before any checklist: review the tests, not just the code.** For every behavior the change introduces or alters, find the test that would fail without it. No test for new behavior is a finding (R8), not a detail.

---

## API / contract

- Does any public signature, return shape, error type or on-the-wire field change?
- If so, is **every** caller and every reader updated in the same change?
- Is a new field optional/back-compatible for existing clients, or is this a breaking change stated as one?
- Are error cases part of the contract — status codes, error bodies, null vs absent?
- Versioning: does this need one, and is it the project's convention?

*Anti-pattern:* changing a response shape and only fixing the one caller in the diff.

## DB / migration

- Is the migration reversible, or is the irreversibility stated and accepted?
- Does it lock a large table, rewrite data, or run online — and is that safe at the expected size?
- Are old and new code compatible during the deploy window (expand/contract, backfill)?
- Are constraints/indexes added in the right order for the data already present?
- Is there a rollback path, and does the change preserve data if it runs twice?

*Anti-pattern:* a `NOT NULL` column added with no default to a populated table.

## Concurrency

- Shared state (module globals, caches, singletons) — is the access guarded?
- Is there a check-then-act (read-modify-write) that a second thread/request can interleave?
- Are locks held across I/O, and in a consistent order (no deadlock)?
- Async: any blocking call inside an event loop, or an unawaited coroutine?
- Idempotency of the operation under retry or duplicate delivery.

*Anti-pattern:* `if not exists: create()` with no lock or unique constraint behind it.

## Input / security boundary

- Every new input crossing a trust boundary is validated at the edge (type, range, size, encoding).
- Injection: SQL, shell, path/traversal, template, deserialization — built from user input?
- Authorization: is the new path checked for the right permission, not just authentication?
- Secrets: nothing new hardcoded, logged, or returned to the client.
- Output: is untrusted data escaped/serialized for its sink (HTML, SQL, shell, header)?

*Anti-pattern:* trusting a value because "it comes from our own frontend".

## Performance

- Any new work inside a loop, or an N+1 query on a hot path?
- Unbounded growth: caches, lists, retries, memory held per request?
- Complexity change: did an O(n) path become O(n²)?
- Is a new synchronous call (network, disk, subprocess) on a latency-critical path?
- Is the optimization measured, or just assumed? Name the evidence.

*Anti-pattern:* fetching inside a loop "because it was simpler".

## Error handling

- Are failures caught at the level that can act on them, not swallowed?
- Does a caught error still surface somewhere (log, metric, re-raise) or vanish silently?
- Are resources released on the error path (files, connections, locks) — `finally`/context manager?
- Does the error message help the next reader find the cause, without leaking internals?
- Do partial failures leave consistent state (transaction, cleanup, compensating action)?

*Anti-pattern:* `except Exception: pass` and a bare `finally` that masks the original error.

## Config

- New config has a safe default and is documented where the project documents config.
- Is the value validated at load, not at first use deep in the code?
- No secret in the default, and no config read at import time that should be lazy.
- Does changing the value require a restart, and is that acceptable/expected?
- Environment parity: does it behave the same in test, dev and prod?

*Anti-pattern:* a new required setting that silently becomes `None` when unset.
