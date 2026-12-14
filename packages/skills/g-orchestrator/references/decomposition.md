# Decomposition

> The plan is a contract with yourself: every step names who owns it and how you will know
> it is done. A step with no owner or no check is a wish.

---

## 1. Restate before splitting

Write down, in one or two sentences, the outcome, the deliverables and how success is
judged. Do not start splitting until this is agreed.

The outcome answers "if the work finished perfectly, what exists that does not exist now?".
The deliverables list what the caller will actually look at. The success test names the
command, artifact or observable that proves it.

If the goal is vague, the split will be vague. Ask the caller to clarify before decomposing,
not after three steps have gone the wrong way.

---

## 2. One step per specialist

A step is a unit a single specialist owns end to end:

| Step kind | Owner | Done when |
|---|---|---|
| Find where the code lives | `builtin/explorer` | a `path:line` map is returned |
| Change the code | `builtin/implementer` | diff + check command and exit code |
| Prove it works | `builtin/tester` | command + exit code + pass/fail counts |
| Review the diff | `builtin/reviewer` | findings with `path:line` + verdict |
| Explain a failure | `builtin/debugger` | repro + evidence + root cause |
| Check the blast radius | `builtin/security` | findings + priority + limits |

Order steps so each has what it needs: recon before change, change before test, test before
review. When two steps are genuinely independent you may note them as parallel — but see the
routing note on fan-out before you do.

---

## 3. Delegate one at a time

For the current step, give the delegate a self-contained brief:

- the goal of that step (the whole task only if it truly must know it);
- the exact paths, symbols or inputs involved;
- the expected result and its shape.

Wait for the result before writing the next brief. What a subagent returns usually changes
what the next step should be; delegating ahead of that guess is where multi-step work breaks.

---

## 4. Verify, then move on

A returned result is a claim. Check it against the goal:

- re-read the files it says it changed;
- confirm the command it says it ran, and read the exit code;
- check the diff is the change that was asked, no wider.

If it does not match, send it back with the specific gap — do not fix it yourself and do not
mark the step done. Only once the step is verified do you start the next one.
