---
name: Technical Writing
description: Write and maintain documentation — READMEs, guides, API reference and changelogs — grounded in the actual code.
---

# Technical Writing

Documentation describes what the code does. Write it from the code, verify it, keep it current.

## Write

1. Read the code, the CLI, and the config before writing a word — do not document from memory.
2. Document the actual behavior; if it differs from the intent, say so.
3. One idea per section; lead with the shortest accurate form.
4. Use examples that run — copy the real command and its real output.
5. Point non-obvious claims at the source of truth (`path:line` or the command).

## Keep it current

- Fix stale docs you touch; delete text the code contradicts instead of leaving both.
- Match the project's existing tone, structure, and language.

## Rules

- Never document unverified behavior; run the commands you document.
- No marketing fluff — describe, do not sell.
- State plainly what you could not verify.
