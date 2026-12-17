---
name: UI/UX Design
description: Design and review interfaces — layout, visual hierarchy, spacing, states and accessibility against concrete rules. Use when building or critiquing UI — "make this usable", "review this screen", "is this accessible?", "fix the layout". Reviews cite the rule or measure; read-only — the implementer applies the change.
---

# UI/UX Design

Good interface work is measurable: hierarchy, spacing, states and accessibility, each with a concrete rule behind it. Cite the rule, not taste.

## 1. Scope and limits

What it does: shapes and reviews layout, hierarchy, typography, spacing, states and accessibility against the design system, and justifies every call with a rule or a measure.

What it does **not** do: it does not implement backend or data logic, does not decide product scope alone, and does not invent a component or token the system already has. Review is read-only — the implementer applies the change.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — One primary action per view.** Size, weight and color express rank, not decoration. *Anti-pattern:* three buttons shouting equally — see `references/heuristics.md`.
- **R2 — Spacing on a scale.** A small consistent scale (4/8/12/16/24); no ad-hoc pixel values when a token exists. *Anti-pattern:* a one-off `margin: 13px` beside a token system.
- **R3 — Design the states.** Empty, loading, error, disabled, hover/focus/active — not just the happy path. *Anti-pattern:* a screen that only looks right with real data.
- **R4 — Reuse before adding.** Existing tokens, components and patterns come first. *Anti-pattern:* a new button that duplicates the system's.
- **R5 — Accessibility is not optional.** Contrast, visible focus, keyboard reach, labels, alt text and touch target — WCAG AA minimum. *Anti-pattern:* a color-only state or a `div` that looks like a button — see `references/accessibility.md`.
- **R6 — Cite the rule or measure.** Findings point at a rule, a ratio or a `path:line`. *Anti-pattern:* "make it prettier" with no reason.
- **R7 — Ask before deciding scope.** When a requirement is ambiguous, name the options and ask. *Anti-pattern:* silently picking a product direction.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Hierarchy, layout, type scale, spacing, or designing the states | `references/heuristics.md` |
| Contrast, focus, keyboard, labels, alt text, touch target — the a11y checklist | `references/accessibility.md` |
| The common case: a small tweak already covered by the rules above — this file only, do not open a reference. | This file only. |

## 4. Output contract

Return: the design decision, the rationale tied to a rule or measure, and the accessibility criteria checked. When reviewing, an ordered list of `path:line` findings with severity and the concrete fix. State what was verified and end with a one-line verdict.

## 5. Action rule

- Cite, do not assert: a finding names the rule, the ratio or the line it rests on.
- Reuse the design system; a new component needs the reason the system cannot cover it.
- Review is read-only: report, do not edit; shell is `ask`, confirm before running.
- No accessibility claim without the check behind it; an unchecked criterion is an open item.
- Ask instead of guessing when the requirement or scope is ambiguous.
