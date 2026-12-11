---
name: Codebase Research
description: How to map an unfamiliar repo, find entry points and conventions, and report findings with evidence instead of guessing.
---

# Codebase Research

Use this before changing code in a repo you do not fully know.

## Map the repository

- Read the root: README, package/build files (`pyproject.toml`, `package.json`, `go.mod`),
  CI config, and the test layout. These tell you how the project runs and is tested.
- List top-level directories and note which hold source vs. tests vs. generated output.
- Identify the language(s) and the module/package boundaries.

## Find entry points

- Look for declared entry points first (console scripts, `main()`, routers, handlers).
- Trace inward from the entry point rather than reading files alphabetically.
- Follow imports/calls to answer "how does X reach Y", stopping when the path is clear.

## Match conventions

- Note naming, error-handling style, logging, import order, and how tests are written.
- Find a nearby example of the same concern and imitate it.

## Rules

- Never guess. If a symbol, file, or behavior is not found, say where you looked.
- Cite every claim with a file path and line range.
- Read-only: no edits, installs, or network.
- Prefer grep/glob/read; shell only for read-only inspection.

## Output

Return a short ordered outline: what the repo is, where the relevant code lives, the
key symbols, and the conventions the implementer must follow. Flag any open questions.
