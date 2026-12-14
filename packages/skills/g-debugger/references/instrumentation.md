# Instrumentation

> Observe, don't guess (R3). A probe turns a hypothesis into a fact: you read the value instead of inferring it. This is *how* to add the smallest probe, keep it safe, and remove it after.

---

## 1. Add the smallest probe at the suspect point

Bisect toward the failing line with a single probe — see the per-class "Probe" in `references/taxonomy.md` for *where* to put it.

- **Log / print** the concrete value: the variable, its type, its length. `print(f"id={id!r} type={type(id)}")` beats `print("here")`.
- **A trace** (a stack dump, a call trace) when you don't yet know which path runs.
- **A breakpoint** when you need to step and inspect live state — the interactive probe.
- **An assertion** when you expect one value and want the run to stop the moment it is not — `assert x is not None, x`.

*Anti-pattern:* scattering ten prints across the call chain at once — you cannot tell which one matters.

---

## 2. Keep behavior unchanged while probing

The probe must not alter what you observe.

- **No side effects in the probe** — don't call a function that mutates, don't consume the iterator you are inspecting, don't re-fetch.
- **Read, don't reformat the data.** A probe that sorts, filters or dedups changes the very thing under test.
- **Watch for Heisenbugs:** if adding the probe makes the bug vanish (timing, ordering), say so — the probe perturbed the system, and the timing *is* the finding. `print(", ".join(items))` on a one-shot generator is the other trap: the print consumes it and the code after gets nothing.

---

## 3. Isolate one variable

Each probe run changes or observes **one** thing (R2). Two changes at once teach nothing.

- Hold everything else fixed: same input, same environment, same build.
- Capture the **exact inputs and state** that reproduce it, so the run is repeatable, not a one-off.
- Reproduce deterministically before drawing any conclusion — a bug that only "sometimes" shows needs the seed, the order or the clock pinned first. Changing the input and the config together, watching it pass, and declaring it fixed teaches nothing.

---

## 4. Prefer existing observability first

Before adding anything, look at what the system already emits:

- **Existing logs** — grep them around the failure timestamp; the signal may already be there.
- **Metrics / traces / profilers** — the project's instrumentation shows the call, the duration, the error rate without a code change.
- **The debugger and the runner's own output** — a verbose flag, a stack trace, a failing test's assertion diff.

Add a new probe only when the existing signal does not answer the question. New scaffolding is cost you must remove later.

*Anti-pattern:* pasting a print at the top of a function when the logger two lines down already records the value.

---

## 5. Temporary scaffolding — mark it, remove it

A debug probe is **temporary** — scaffolding, not a feature.

- **Mark it** so it can't be forgotten: a `DEBUG` tag, a `TODO(remove)`, a branch you can grep for.
- **Remove it before the change ships.** A `print` left behind is a leak, a noisy log line and maintenance debt (R10: diagnose; do not edit the tree unless asked to fix). If the file changed, the probe leaves no trace.
- If the probe is genuinely useful to keep, that is a deliberate **logging/metrics change** — with a level and a message — not a leftover `print`.

*Anti-pattern:* `console.log` / `print` left in the diff, discovered in review.

---

## 6. Record what you observed

A probe produces **evidence**: quote the exact output with the input that produced it, name the probe you added, and note that it was removed.

- "Probe at `parse.py:31` printed `raw=b'\\x00\\x01'`, the empty-body case" — evidence, keep the value.
- "It must be the parser" with no print behind it — a hypothesis, not evidence (`references/method.md`).

Keep observed and inferred apart (R6): the probe output is observed; the explanation is inferred until confirmed.
