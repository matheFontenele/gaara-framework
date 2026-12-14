# Failure taxonomy

> Classify the failure first — the class decides where to look and what to rule out. The classes overlap; the point is to stop staring at the wrong layer.

---

## Build / config

**Looks like:** the build fails; a dependency is missing; the app starts with the wrong settings; "works locally, not in CI".

- **Localize:** read the *first* error, not the last — the cascade below it is noise. Diff the environment: variables, versions, lockfiles, working directory, the config file actually loaded.
- **Probe:** print the resolved config and the tool versions at the point of failure. A version mismatch and a wrong env var look identical until you print them.
- **Trap:** "clean and rebuild" without understanding why it built before. It may pass now and return.

## Logic

**Looks like:** a wrong result, an off-by-one, a branch that never runs, `None` where a value was expected.

- **Localize:** minimize the input; add a probe at the boundary where the value is still good and where it is already bad — the bug is between the two.
- **Probe:** one assertion, one `print`, one breakpoint on the exact line. Read the value; do not re-read the code and guess.
- **Trap:** trusting a value "because it must be right"; observe it.

## Environment

**Looks like:** passes on one machine, fails on another; a path, permission, locale, CPU/arch or OS difference.

- **Localize:** compare the two environments on the axes that matter — OS, runtime version, filesystem case-sensitivity, locale/timezone, available memory/ports, container vs host.
- **Probe:** log the concrete values that differ (`sys.platform`, `os.getcwd()`, `locale`, the resolved binary path).
- **Trap:** assuming the difference is your code when the runtime or the filesystem is the variable.

## Flaky / time

**Looks like:** the same input passes or fails at random; order-dependent; "it passed on the re-run".

- **Localize:** run it N times, and in isolation vs in the suite. A test that fails only in the full suite is an ordering/shared-state bug; one that fails under load is a timing/race bug.
- **Probe:** set the seed, freeze the clock, capture the order. Distinguish a production race from a test-only flake — they have different fixes.
- **Trap:** re-running until green. That erases the signal (see the flaky policy in the testing skill).

## Dependency

**Looks like:** a failure that appears after a version bump, a new transitive package, an API change in something you do not own.

- **Localize:** pin/diff the versions; read the changelog of the bumped package. Reproduce with the old and new version side by side.
- **Probe:** is the call still valid at the version installed? Print the installed version and the signature it now expects.
- **Trap:** patching around a third-party change that should be handled by pinning or adapting at the seam.

## Data

**Looks like:** it works for most records but not one; a migration that half-applied; duplicate or malformed rows; an encoding issue.

- **Localize:** find the specific record that fails and compare it to one that passes — the difference *is* the bug. Check the schema against the data actually present.
- **Probe:** query the exact offending row; check for nulls, unexpected types, duplicate keys, encodings.
- **Trap:** fixing the one row by hand instead of the code (or migration) that produced it — the next row fails the same way.

---

## Using the taxonomy

1. **Name the class** (one or two, if the failure spans a seam).
2. **Jump to that class's "Localize"** — it is the fastest path inward.
3. **Confirm with a probe from that class** before proposing a fix.
4. If two probes from two classes both fit, the seam *between* them is the place to look.
