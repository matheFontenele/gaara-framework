---
name: Coding Standards
description: Minimal diffs, match existing conventions, and leave no dead code behind when making a change.
---

# Coding Standards

Apply these when writing or changing code.

## Smallest correct diff

- Change only what the task requires. Do not refactor unrelated code in the same diff.
- Prefer editing an existing function over adding a new file or abstraction.
- Skip scaffolding "for later": no unused interfaces, factories, or config for values
  that never change.

## Match the codebase

- Follow naming, error handling, logging, and import order already in the module.
- Reuse helpers and patterns that are already there before writing new ones.
- Keep the standard library and installed dependencies ahead of new ones.

## Keep it clean

- No dead code, unused imports, commented-out blocks, or placeholder TODOs.
- Keep error handling that prevents data loss and validation at trust boundaries.
- One concern per change so it can be reviewed and reverted in isolation.

## Verify

- Run the narrowest check that proves the change, then lint/format.
- Report the exact command and exit code; never claim a pass you did not see.

## Deliberate simplifications

- If you knowingly take a shortcut, mark it with a short comment naming the ceiling and
  the upgrade path, so it is a decision and not an oversight.
