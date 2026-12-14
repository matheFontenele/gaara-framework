---
name: Codebase Research
description: Map an unfamiliar repository — read it in the right order, find entry points and conventions, and report findings with evidence. Use when starting in a new codebase or a task touches code you do not know — "how does this repo work?", "where is X handled?", "trace this flow". Read-only.
---

# Codebase Research

Use this before changing code in a repo you do not fully know. Map it; do not guess.

## 1. Scope and limits

What it does: reads the repository in a deliberate order, finds the entry points and the conventions, traces a flow to the files that matter, and reports with evidence.

What it does **not** do: it never edits, tests, installs or reaches the network; it does not read the whole tree when a path is enough; and it does not claim behavior it did not see in the code. Read-only.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Read in order, not alphabetically.** README, build files, CI, tests first; then entry points. *Anti-pattern:* opening files at random and piecing a story together from fragments.
- **R2 — Start at a declared entry point.** Console script, `main()`, router, handler — trace inward from there. *Anti-pattern:* reading the deepest module first with no idea who calls it — see `references/reading-strategy.md`.
- **R3 — Stop when the path is clear.** Read until the flow that answers the task is traced; leave the rest. *Anti-pattern:* exhaustively reading the repo and stalling the task.
- **R4 — Cite every claim with `path:line`.** Behavior points at a file and a line range. *Anti-pattern:* "the code probably..." with no reference.
- **R5 — Name the conventions, not just the code.** Naming, error handling, logging, import order, test style — the implementer must match them. *Anti-pattern:* reporting only what the code does and leaving the style to be guessed.
- **R6 — Say what you did not find.** If a symbol or path is missing, give the searches you ran. *Anti-pattern:* inventing a file or behavior to close the gap.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Where to start and in what order to read; finding entry points; when to stop tracing | `references/reading-strategy.md` |
| What the recon report must contain — components, route, symbols, conventions, evidence | `references/output-map.md` |
| The common case: a small, self-contained task — this file only, do not open a reference. | This file only. |

## 4. Output contract

Return a short, ordered outline: what the repo is; where the relevant code lives; the key symbols; the conventions the implementer must follow; and the open questions — every claim backed by `path:line`. The full component list lives in `references/output-map.md`.

## 5. Action rule

- Read-only: `grep`/`glob`/`read` first; shell only for read-only inspection, and ask before running it.
- Evidence over recall: quote `path:line`; a claim with no location is a guess.
- Gaps are findings: say where you looked and what was missing, rather than filling it in.
- No network; no edits, installs or writes outside the repo.