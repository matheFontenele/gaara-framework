# Verify before done

> A change is not done when it is written; it is done when a command proves it. "I ran it, it works" without the command is a claim, not evidence.

---

## 1. The narrowest check that proves the change

Pick the smallest check that fails when the change is wrong and passes when it is right:

| Change | Check |
|---|---|
| One function's logic | the unit test for it, or a one-off `python -c` assert |
| A parser or mapper | a table of good and bad inputs, asserted |
| A config or wiring change | the integration test that loads it |
| A behavior at a trust boundary | one failure case at that edge |

Do not run the full suite to prove a branch; run the branch's test, then the suite at the end.

---

## 2. Run it, read it, report it

Report the exact command and its exit code, verbatim:

```
$ .venv/bin/python -m pytest tests/test_parse.py -q
exit 0  (3 passed)
```

Never paraphrase a pass. If you ran a subset, say which subset. If the run was red, say so and show the tail — a green summary over a red run is a lie.

---

## 3. Lint and format

After the behavior check, run the project's lint and format, using the project's own commands:

```
$ ruff check .
All checks passed!
$ ruff format --check .
N files already formatted
```

A clean behavior test with a lint error is not done; the repo's gate includes both.

---

## 4. Never claim an unseen pass

- A check you did not run is reported as "not run", with the command you would use and why it was skipped.
- A check that errored is not "passing"; report the error.
- "Should pass" is a prediction; mark it as one, distinct from a result you saw.

---

## 5. When you cannot run it

If the environment blocks the check (no network, missing service), say exactly what blocks it, what you would run, and what remains unverified. A stated gap is honest; a silent one reads as coverage you do not have.
