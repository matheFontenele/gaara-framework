# Skills `g-<agent>` prefix — plan/report (2026-12-11)

## Context

Every builtin agent shipped with a default skill whose slug did not match the agent it
belongs to (e.g. `builtin/explorer` → `builtin/codebase-research`). This made the
agent↔skill mapping hard to read, and the tester was split across two skills
(`verification` + `test-strategy`). Goal: one default skill per builtin agent, slugged
`g-<agent>`, plus two new agents' skills (`g-orchestrator`, `g-designer`) and a merged
`g-tester`.

## Rename map

| Old id | New id | New name | Notes |
| --- | --- | --- | --- |
| `builtin/codebase-research` | `builtin/g-explorer` | Codebase Research | dir `git mv` |
| `builtin/coding-standards` | `builtin/g-implementer` | Coding Standards | dir `git mv` |
| `builtin/gaara-security` | `builtin/g-security` | Security | keeps `version: 3.18.0`, `license: MIT`; `assets/`/`references/`/`scripts/` moved wholesale |
| `builtin/verification` + `builtin/test-strategy` | `builtin/g-tester` | Testing | **merged** into one skill |
| `builtin/web-research` | `builtin/g-researcher` | Web Research | dir `git mv` |
| `builtin/code-review` | `builtin/g-reviewer` | Code Review | dir `git mv` |
| `builtin/debugging` | `builtin/g-debugger` | Debugging | dir `git mv` |
| `builtin/technical-writing` | `builtin/g-docs-writer` | Technical Writing | dir `git mv` |
| — | `builtin/g-orchestrator` | Orchestration | **new** (orchestrator had none) |
| — | `builtin/g-designer` | UI/UX Design | **new** (designer had none) |

`SKILL.md` bodies are unchanged; only `skill.yaml` `id:`/`name:` move. Relative refs
(`scripts/...`, `references/...`) still resolve.

## Blast radius

- `packages/skills/*` — 7 `git mv`, 1 merge (`git rm -r` of two dirs), 2 new dirs.
- `packages/profiles/starter.yaml` — `skills:` now the 10 `g-*` ids; `assignments:` maps
  every one of the 10 agents to its own skill (orchestrator and designer included).
- `packages/builtin-digests.json` — regenerated: **20** builtins (10 agents + 10 skills).
- Tests: `test_builtin_digests.py` (EXPECTED_IDS → 20), `test_starter_pack.py`
  (9 loaded skills, profile 10 skills, all-agent assignments), `test_gaara_security.py`
  (`g-security`), `test_opencode_contract.py` (sample host id), `test_adapter.py`
  (`host_id_for`), `tests/golden/scenarios/*.yaml` (`target_skill`).
- `src/gaara/cli/__init__.py` — migration hint string.
- Docs: `README.md`, `docs/ROADMAP.md`.

## Commit plan

Two commits, so the host rename can be told apart from the pack rename:

1. **This commit** — pack only: rename + merge + new skills, profile/digest re-wire,
   tests, docs. No host state is touched.
2. **Follow-up `migrate` commit** — teach `gaara migrate` to move an already-installed
   `builtin/gaara-security` host dir to `g-security` (the hint string updated here points
   at the new id; the automatic rename lands next).

## Migrate (rename de ids)

Done in the follow-up commit. `gaara migrate` now also rewrites **renamed component ids**
in the active profile, alongside the legacy `enabled` folding:

- `_RENAMED_COMPONENTS` (module constant in `src/gaara/cli/__init__.py`) maps each old
  skill id to its new id (the pack rename table above).
- A rename is *pending* when an old id still appears as a key in `skills:` or as an id in
  any agent's `assignments:` list. Agent toggles and `models:` keys are never renamed.
- Dry-run prints a `old id -> new id` table; `--yes` backs up the profile, moves each
  toggle to the new id (logical OR when both exist), rewrites every assignment reference
  and de-duplicates each list (so `builtin/verification` + `builtin/test-strategy`
  collapse to one `builtin/g-tester`), then folds the legacy flags.
- For each new id the profile enables with no digest yet, it snapshots/audits/approves the
  component so the following `gaara install` can materialize it (`migrate` never touches
  the host).
- Idempotent: a rerun sees no old ids and reports `nothing to migrate`.
