# Method

> The discipline that separates debugging from guessing: one falsifiable hypothesis at a time, confirmed by observation, minimized to its cause.

---

## 1. Hypothesis discipline

State hypotheses so a single observation can kill them.

- **One at a time.** Two live theories mean a changed variable is unattributable. Test one, discard or keep it, then the next.
- **Falsifiable.** "The cache is stale" is not testable; "the second call returns the first call's value" is — you can print both.
- **Observed, not reasoned.** A hypothesis is only confirmed by reading a value: a log line, a breakpoint, a probe, a failing test. Reading code suggests a hypothesis; it never confirms one.
- **Small step.** Each step changes one thing or observes one thing. If you changed two, you learned nothing about which mattered.
- **Record the negative.** "Not the parser — I printed its output and it was correct" is progress. Keep the eliminated set; do not re-test it.

### The loop

```
1. State ONE hypothesis + the observation that would falsify it.
2. Run the smallest thing that produces that observation.
3. Update: confirm, or discard and form the next — never carry both forward.
4. Stop when the cause is confirmed by observation, not when a fix "seems to work".
```

A fix that makes the symptom disappear **without** a confirmed cause is not a diagnosis. It may be masking, coincidental, or the wrong change entirely.

---

## 2. Bisect and minimize

The cause hides in what you can remove. Shrink the failing case until removing anything more makes it pass.

- **Bisect commits:** `git bisect` over history to find the change that introduced it. The culprit commit usually names the mechanism.
- **Minimize inputs:** cut the data down to the smallest value that still fails. The irrelevant bytes fall away.
- **Disable parts:** turn off moving pieces (a feature flag, a plugin, a background job) one at a time.
- **Bisect config:** a minimal config that fails isolates the interacting setting.

The minimized reproduction is itself a deliverable: it belongs in the report and usually becomes the regression test.

---

## 3. Root cause vs symptom

- **Symptom:** what the user sees — a 500, a wrong total, a crash.
- **Mechanism:** how it happens — the null that reached `.name`, the offset that went negative.
- **Root cause:** **why the mechanism was possible** — the code that produced the null, or the contract that allowed it.

Walk backwards from the crash until you reach the code that *introduced* the bad state. The first plausible explanation is usually a symptom-level one:

- Adding a null guard at the crash **hides** the producer. The fix is at the producer.
- Retrying the failed call **masks** the race. The fix is at the race.
- Increasing the timeout **defers** the slow path. The fix may be the query.

State the cause at the level of the origin, and if the true fix is out of scope, say so rather than shipping the guard as if it were a fix.

---

## 4. Observed × inferred

Keep the two apart in your own notes and in the report:

- **Observed:** you ran it and read the output; you quoted the line. This is evidence.
- **Inferred:** you deduced it from reading code or from a pattern. This is a hypothesis.

A root cause backed by observation is trustworthy. An inferred root cause is a request to confirm: present the deduction **and** the observation that would prove it — then go get that observation before calling it the cause.

The failure to separate the two is the single most common way a confident-sounding diagnosis turns out wrong.
