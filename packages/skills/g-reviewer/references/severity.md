# Severity rubric

> Classify every finding on this scale, and say why the level holds. Severity sets the order and the verdict; it is not a feeling.

---

## 1. Levels

| Level | Definition | Blocks merge? | Example |
|---|---|---|---|
| **blocker** | The change is wrong or unsafe: it can corrupt data, break a caller, ship a security hole, or make the build/tests fail. | Yes | A handler now reads `user.id` from an unvalidated query param and deletes the matching account without an ownership check. |
| **major** | A real defect or a missing piece that will bite soon: an unhandled error path, a race, a behavior change with no test, an API change that silently breaks a contract. | Yes (or a strong objection) | The retry loop catches `Exception`, so a `KeyboardInterrupt` and a programming error are both swallowed and retried forever. |
| **minor** | Correct but improvable: a clearer name, a duplicated block, a missing edge-case test, a dead branch. Fix now or soon. | No | A local `d` holds a parsed date where the surrounding code spells out `deadline`. |
| **nit** | Preference, not correctness. The change works either way. | No | Import order, an extra blank line, a subjective comment wording. |

A **nit is never a blocker**. If you cannot name the consequence, it is not a blocker.

---

## 2. Decision rules

1. **Ask "what breaks?" before "how much do I dislike it?".** Severity follows the consequence, not the effort to fix.
2. **Consequence beats size.** A one-character wrong operator that corrupts data is a blocker; a 200-line refactor that behaves identically is a nit at most.
3. **Data loss and security outrank everything.** Anything that can lose, leak or corrupt data, or open an input boundary, is at least major.
4. **A behavior change with no test that would fail without it is at least major** (R8). Missing coverage is not a nit when the behavior is new.
5. **A broken contract is major.** Changing a public signature, an on-the-wire shape or a stored format without updating every caller/reader is major even if the change "works".
6. **Escalate on reach:** a defect on a path every request takes outranks the same defect on a rarely used branch.
7. **Never inflate to win the argument, never deflate to be agreeable.** Rate the change in front of you.

---

## 3. When in doubt

- **Between two levels, pick the lower one and say so** — then let the fix decide the effort. Do not upgrade to force attention.
- **If you cannot yet tell the consequence, it is a question, not a finding.** Ask, or mark confidence low and state what would settle it.
- **If two reviewers would disagree, the level is a judgement call — state the reasoning** so the author can push back.
- **A blocker must cite the failing behavior or the failing command.** "This feels risky" is not a blocker.
- **Style noise is a nit at most.** The project's linter is the authority on format; you are not.

---

## 4. Observed vs inferred

Severity is separate from confidence, and confidence is separate from origin.

- **Observed** — you read the line and quoted it, or you ran a command and saw it fail. Cite the `path:line` or the command.
- **Inferred** — you reason that it *could* fail. Say so, and lower confidence unless the code makes the failure certain.

A **blocker backed by observation** (the failing test, the traced caller) is trustworthy. An **inferred blocker** is a request to confirm, not a verdict: present it with the exact scenario and the evidence that would prove it. Never let an inferred finding carry the same weight as one you saw — that is how reviews turn into arguments about opinions.

---

## 5. Worked examples

**Blocker — observed.**
```
src/api/delete.py:42 — blocker
Problem:      account_id comes from request.args["id"] and is passed to
              session.delete() with no check that it belongs to the caller.
Why it matters: any authenticated user can delete another user's account.
Smallest fix: load the account filtered by the session's user id; 404 if no match.
Confidence:   high — traced the handler in this session.
```

**Major — inferred.**
```
src/jobs/retry.py:18 — major
Problem:      the except catches Exception and retries unconditionally, so a
              programmer error (TypeError) is retried forever instead of failing.
Why it matters: a bad payload becomes an infinite retry loop and hides the real bug.
Smallest fix: catch the specific transient exception; let the rest propagate.
Confidence:   medium — inferred from the signature; confirm the raised type.
```

**Nit — observed.**
```
src/jobs/retry.py:5 — nit
Problem:      local `d` holds the parsed deadline where the file elsewhere spells it out.
Smallest fix: rename `d` to `deadline`.
Confidence:   high.
```
