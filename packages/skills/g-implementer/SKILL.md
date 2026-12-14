---
name: Coding Standards
description: Make the smallest correct change — match existing conventions, edit rather than add, and verify with a command. Use when writing or fixing code — "implement this", "add X", "make the smallest fix", "keep the diff small". Reports the diff and the check's command and exit code.
---

# Coding Standards

Apply these when writing or changing code. The best diff is the one that had to exist.

## 1. Scope and limits

What it does: reads the surrounding code, makes the minimal change that satisfies the task, matches the module's conventions, and proves it with the narrowest check.

What it does **not** do: it does not review or re-architect, it does not widen scope into unrelated code, and it does not add a dependency or abstraction the task did not ask for. It never claims a check it did not run.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Smallest diff that works.** Change only what the task requires. *Anti-pattern:* refactoring an unrelated function "while I am here" — see `references/diff-minimization.md`.
- **R2 — Edit, do not add.** Prefer changing an existing function over a new file, interface or factory. *Anti-pattern:* an abstraction with one implementation, or config for a value that never changes.
- **R3 — Match the module.** Naming, error handling, logging, import order, test style — imitate the nearest example. *Anti-pattern:* importing a new pattern into a codebase that already has one.
- **R4 — Skip the scaffolding.** No unused code, placeholder TODOs or "for later" hooks. *Anti-pattern:* dead code you introduce and leave behind.
- **R5 — Keep the guards.** Validate at trust boundaries; keep error handling that prevents data loss. *Anti-pattern:* deleting a validation or a rollback to make the happy path shorter.
- **R6 — Mark deliberate simplifications.** A shortcut gets a short comment naming the ceiling and the upgrade path. *Anti-pattern:* an unstated shortcut that reads as an oversight.
- **R7 — Verify before done.** Run the narrowest check that proves the change, then lint and format. *Anti-pattern:* claiming it works without a command — see `references/verify-before-done.md`.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| The diff is growing, the task invites a refactor, or you are tempted to add a file or abstraction | `references/diff-minimization.md` |
| Deciding what to run to prove the change; reporting the check; lint and format | `references/verify-before-done.md` |
| The common case: a small, self-contained task — this file only, do not open a reference. | This file only. |

## 4. Output contract

Deliver, in this order: the diff (or a one-line summary of it); the exact check command and its exit code, or "not run, and why"; any deliberate simplification with its upgrade path. Point at `path:line` for what changed.

## 5. Action rule

- One concern per change; do not bundle an unrelated refactor into the diff.
- Run the check and report the command and exit code; never claim a pass you did not see.
- Ask before a command that writes outside the repo, or a change that reaches scope you were not given.
- Standard library and installed dependencies first; a new dependency needs a reason the task stated.