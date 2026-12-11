# Panel skill source: GAARA JSON + migrate orphan prune (2026-12-11)

## Intent

The `/gaara_manager` (and `ctrl+g`) skill dialog sourced its add/remove lists from the
**host** (`context.data.location.skill.list`), so it could only add a skill already
materialized into the host and could not see GAARA-only skills, disabled skills, or
candidates. Source the list from GAARA instead: add a machine-readable
`gaara agent skills list <agent> --json`, parse it in the panel, and fall back to the
host listing only when GAARA/JSON is unavailable. Because `gaara migrate` now rewrites
renamed skill ids in profiles, an old-id registry record can be left **orphaned** (no
profile references it); teach `migrate` to prune those stale records so the store does
not accumulate dead entries.

## Goals

- `gaara agent skills list <agent> --json` emits a single JSON object with `agent`,
  `assigned`, `candidates`, `available`. Human output unchanged.
- The panel `/gaara_manager` skill dialog lists GAARA ids (assigned + available) parsed
  from that JSON, keeping the existing host-based fallback intact.
- `gaara migrate` removes renamed old-id registry records that no global profile
  references, and prunes their snapshot only when no surviving record shares its digest.
- `gaara migrate` stays idempotent; panel never writes state except through the runner.

## Non-goals

- No new dependencies; no host write from the panel outside the `gaara` runner.
- No change to the human (`--json`-less) `agent skills list` tables.
- No deletion of an external source directory (only managed store/registry state).
- No project-scope orphan pruning: only global profile files are consulted.

## Decisions

1. **JSON shape** mirrors `gaara list --json` emission (`console.print(json.dumps(...))`):
   `{"agent", "assigned":[{"id","enabled","installed"}], "candidates":[{"id","tags"}],
   "available":[<id>]}`. `available` = known skill ids not assigned to the agent.
2. **Orphan definition**: an old id in `_RENAMED_COMPONENTS` that still has a registry
   record AND is referenced by NO global profile (agents keys, skills keys, or any
   assignment value). Referenced old ids are kept (the rename covers them).
3. **Snapshot prune guard**: after removing orphan records, delete a snapshot dir only
   when no remaining registry record shares its digest (content-addressed sharing).
4. **Panel source order**: GAARA JSON first; if the runner/JSON is unavailable or parses
   to empty `assigned`+`available`, use today's host-based listing exactly. Never blank
   the dialog on error.

## Tasks

1. `--json` for `agent skills list` + this doc. Commit `feat(cli): add --json 'agent skills list'`.
2. `migrate` prunes renamed orphan records. Commit `feat(cli): migrate prunes renamed orphan records`.
3. Pure `parseAgentSkillsJson` in `agents.mjs` + node tests. Commit `feat(plugin): parse 'agent skills list --json'`.
4. Rewire panel `manageSkills` to the GAARA JSON. Commit `feat(plugin): source /gaara_manager skills GAARA JSON`.
5. USAGE docs. Commit `docs: note 'agent skills list --json' and skill flow`.
