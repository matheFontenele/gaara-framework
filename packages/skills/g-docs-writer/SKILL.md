---
name: Technical Writing
description: Write and maintain documentation — READMEs, guides, how-tos, API reference and changelogs — grounded in the actual code. Use when documenting or fixing docs — "write the README", "add a how-to", "the docs are stale". Every claim traces to code read or a command run.
---

# Technical Writing

Documentation describes what the code does. Write it from the code, verify it, keep it current — one doc, one purpose.

## 1. Scope and limits

What it does: reads the code, CLI and config, writes the document that fits the reader's need, validates every example by running it, and keeps the text in step with the code.

What it does **not** do: it does not invent a feature, does not change behavior to match the doc, and does not document anything it has not confirmed. It leaves no stale text beside the new.

## 2. Rules

Each rule names the anti-pattern it prevents.

- **R1 — Read before writing.** The code, CLI, config and tests first; confirm the behavior before the first line. *Anti-pattern:* writing from memory of how it "should" work.
- **R2 — One doc, one purpose.** Pick the reader's need — tutorial, how-to, reference or explanation — and write only that. *Anti-pattern:* a how-to that stops to explain the design — see `references/structure.md`.
- **R3 — Document actual behavior.** What the code does, not what it was meant to do; if they differ, say so. *Anti-pattern:* describing the intended design the code never shipped.
- **R4 — Examples that run.** Paste the real command and its real output. *Anti-pattern:* an example you never ran or never trimmed — see `references/accuracy.md`.
- **R5 — Cite the source of truth.** A non-obvious claim points at `path:line` or the command that proves it. *Anti-pattern:* an assertion with nothing to check it against.
- **R6 — Fix or delete stale text.** Delete what the code contradicts instead of leaving old and new side by side. *Anti-pattern:* two paragraphs that disagree, one of them wrong.
- **R7 — Match the project.** Its tone, structure, language and terminology — imitate the docs around you. *Anti-pattern:* importing a foreign style into an existing doc set.
- **R8 — Say what you could not verify.** A gap is stated, not filled with a guess. *Anti-pattern:* an unverified behavior asserted as fact.

## 3. Intent router

Open **only** the reference that matches the task — not both.

| Situation | Reference |
|---|---|
| Choosing the doc type, splitting one that straddles two, or the anatomy of a README | `references/structure.md` |
| Anchoring claims in the code, validating examples, an honest changelog | `references/accuracy.md` |
| The common case: a short, obvious edit — this file only, do not open a reference. | This file only. |

## 4. Output contract

Return the doc(s) written and what was validated against the code: the commands run and the sources read. State plainly what remained unverified, so the reader knows where the doc stops.

## 5. Action rule

- Anchor, do not assert: each non-obvious claim points at the code or the command.
- Run the examples you document; an example you did not run is a claim, not a fact.
- Delete contradictions rather than keeping both; the code is the source of truth.
- No marketing fluff, and no "planned" feature dressed as present.
- Ask instead of guessing when the target doc or audience is ambiguous.
