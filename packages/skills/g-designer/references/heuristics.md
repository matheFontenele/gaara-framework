# Heuristics

> A design argument is a claim about the user. Back it with a rule or a measure, not with taste. The ten heuristics below are the shared vocabulary for that argument.

---

## 1. Nielsen's ten, in practice

1. **Visibility of system status** — the UI shows what is happening: a spinner while loading, a saved check after submit.
2. **Match to the real world** — the user's words, not the schema's: "Deposit", not `credit_ledger_entry`.
3. **User control and freedom** — undo, cancel, and back out of a flow without losing work.
4. **Consistency and standards** — same action, same label, same place across screens.
5. **Error prevention** — disable the impossible; confirm the destructive.
6. **Recognition over recall** — show the options; do not make the user remember an ID from another screen.
7. **Flexibility and efficiency** — a shortcut for the expert, a clear path for the novice.
8. **Aesthetic and minimalist design** — every element earns its place; cut what does not inform.
9. **Help users recover from errors** — plain-language message, the cause, the fix.
10. **Help and documentation** — in context, task-shaped, searchable.

Cite the heuristic by name in a finding: "recognition over recall — the order id only exists on the previous screen."

---

## 2. Hierarchy and layout

- One primary action per view; rank the rest below it.
- Size, weight and color carry rank; do not use all three at once for the same level.
- Align to edges — left, baseline, center — and hold them; a stray centered block in a left-aligned page reads as a mistake.
- Group related items with proximity; separate unrelated groups with space, not a divider everywhere.
- Reading order in the DOM matches visual order: keyboard and screen reader both follow the DOM.
- Whitespace is structure, not leftover space; it says what belongs together.

---

## 3. Type scale and spacing

- Use a small scale, not free-form sizes: e.g. 12/14/16/20/24/32. A heading is a step on the scale.
- Line length 45–75 characters; line-height ~1.5 for body, ~1.2 for headings.
- Spacing on a consistent base: 4- or 8-px multiples. Space *between* groups is larger than *within* a group.
- Do not encode meaning in spacing alone — pair it with a heading or a label.

---

## 4. States

Design every state, not just the happy path.

| State | What the user needs |
|---|---|
| Empty | why it is empty, and the one action that fills it |
| Loading | progress, and whether it can be cancelled |
| Error | what failed, in plain words, and how to retry |
| Partial | what loaded, what did not, and the retry |
| Disabled | why it is disabled, not just that it is grey |

An empty state is not a blank panel; a loading state is not a frozen screen that looks broken.

---

## 5. Reporting a finding

Order findings by impact on the user. Each one: what is wrong, which heuristic or measure it breaks, and the concrete fix. "The primary button carries the same weight as the secondary (hierarchy — R1); make it filled and the secondary outlined, `Button.tsx:42`."
