---
name: Version Control
description: Organize and protect the version-control flow — inspect status, plan small coherent commits, guide merges/conflicts and prepare releases, with explicit approval for mutating and remote operations and never committing implicitly. Use when working with git — "what changed?", "how do I commit this?", "resolve this conflict", "prepare a release".
---

# Version Control

Git is powerful and unforgiving: inspect first, plan, and never act on a side effect.

## 1. Scope and limits

What it does: reads the repository state, recommends branch and commit strategy, prepares small coherent commits, guides merges and conflict resolution, and prepares releases — always with the right approvals.

What it does **not** do: it never edits application code, never runs remote or destructive git operations without explicit per-operation authorization, never commits implicitly, and never includes secrets or generated artifacts in a commit.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Inspect before acting.** Read status, branches, log, and diff before planning anything. *Anti-pattern:* planning a commit or rebase without knowing the working tree — see `references/inspect-state.md`.
- **R2 — Plan the commit explicitly.** State the message, the files, and what stays out before running git add/commit. *Anti-pattern:* committing whatever is staged in a screenshot of the whole tree.
- **R3 — Keep commits small and coherent.** One concern per commit; match the project's history. *Anti-pattern:* a giant kitchen-sink commit that cannot be reviewed or reverted cleanly.
- **R4 — Get explicit approval for mutating operations.** Mutating git commands need confirmation; destructive or remote ones need a separate, specific authorization. *Anti-pattern:* treating a general go-ahead as permission for push --force or reset --hard — see `references/approvals.md`.
- **R5 — Never include secrets or artifacts.** No .env files, credentials, builds, or unrequested generated output. *Anti-pattern:* adding an ignored secrets file because it was already in the working tree.
- **R6 — Never commit implicitly.** A commit is a deliberate act, never a side effect of an implementation task. *Anti-pattern:* auto-committing because "the work is done".
- **R7 — Present plan and risk before executing.** Commands, expected outcome, and rollback. *Anti-pattern:* running a destructive command and reconstructing the state afterwards.
- **R8 — State what you did not do.** No unverified commit, push, or tag. *Anti-pattern:* claiming a push or release you did not observe complete.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Reading repository state; what to check before a commit, merge or release | `references/inspect-state.md` |
| Whether an operation needs approval, and how to present the plan and risk | `references/approvals.md` |
| The common case: a small, local, fully-authorized commit — this file only, do not open a reference. | This file only. |

## 4. Output contract

Deliver, in this order: the state found; branch/base; files involved; the planned operations; the exact commands that will run; the risks; the approvals required; the result; and the hash of commits/tags when applicable. If nothing was executed, write the plan and state that it was not run.

## 5. Action rule

- Inspect before acting; present the plan and expected risk before any mutating command.
- Remote and destructive operations need separate, specific authorization; never assume it.
- No implicit commits and no secrets: keep the diff small and scoped.
- State what you did not run; never claim a push, commit, or tag you did not observe.
