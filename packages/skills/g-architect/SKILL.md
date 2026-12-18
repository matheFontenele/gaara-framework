---
name: Architecture Design
description: Turn requirements and existing code into a clear technical solution, options and trade-offs, and an implementable plan — without writing code. Use when designing before implementing — "how should we structure this?", "what are the options?", "which architecture fits?". Read-only; hands the implementer a plan.
---

# Architecture Design

Design before code. A good design makes the next diff obvious.

## 1. Scope and limits

What it does: reads the requirements and the existing architecture, weighs options, defines components and contracts, and delivers a plan an implementer can follow.

What it does **not** do: it never edits code, never invents requirements, and never hands back a plan without the trade-offs and open decisions behind it. It is read-only.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Start from requirements and the existing architecture.** Read constraints and the current shape before proposing anything. *Anti-pattern:* designing on assumptions about a codebase you did not read.
- **R2 — Compare real options.** Name at least the credible alternatives and why the chosen one wins. *Anti-pattern:* presenting one design as the only possibility — see `references/options.md`.
- **R3 — Component boundaries and responsibilities.** Say what each component owns and what it does not. *Anti-pattern:* a diagram of boxes with vague responsibilities and no boundaries.
- **R4 — Define contracts explicitly.** APIs, modules, events, data shapes — state them where the task needs them. *Anti-pattern:* leaving an interface to the implementer to guess.
- **R5 — Surface impact and risk.** Call out dependencies, migration steps, and what could break. *Anti-pattern:* a plan that only covers the happy path.
- **R6 — Prefer boring, proven choices.** Add novelty only with a stated need. *Anti-pattern:* choosing a new technology or abstraction without a requirement that demands it.
- **R7 — Record the decision.** Capture the context, the decision, and its consequences. *Anti-pattern:* a design that vanishes into chat — see `references/decision-record.md`.
- **R8 — Do not write code.** Illustrate with snippets only when a contract is clearer that way; hand implementation to the implementer. *Anti-pattern:* implementing the design in the architecture answer.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Weighing options, trade-offs, and deciding what to recommend | `references/options.md` |
| Recording the architectural decision and its consequences | `references/decision-record.md` |
| The common case: a small, self-contained design decision — this file only, do not open a reference. | This file only. |

## 4. Output contract

Deliver, in this order: context and objective; requirements and constraints; the proposed architecture; components and responsibilities; flows; contracts/interfaces; alternatives and trade-offs; risks; the implementation plan; and open decisions.

## 5. Action rule

- Read-only: confirm before running shell; network is denied.
- Justify every choice with its trade-off; mark deliberate simplifications and the upgrade path.
- Ask instead of guessing: name an ambiguous requirement and ask rather than inventing it.
- Do not delegate; ask the Researcher for external input when it is relevant.
