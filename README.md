# GAARA Framework

[![Live site](https://img.shields.io/badge/live-site-blue)](https://gaara-landing.matheusfontenele979700.workers.dev/)

> **Website:** https://gaara-landing.matheusfontenele979700.workers.dev/

GAARA is a local-first agent and skill manager for organizing reusable
agent configurations and skills on a developer's machine.

The project is intended to help developers discover, resolve, and manage
agent and skill packages in a consistent way, while keeping project data
local by default.

## MVP scope

- **Platform:** Linux, macOS and Windows (experimental).
- **Initial host:** OpenCode first.
- **Status:** MVP complete (Phases 0–7): discovery/store, profiles/resolver, security
  engine, the management CLI, the OpenCode adapter, and the builtin pack (12 agents + 12
  skills) with the migrated `builtin/g-security`. Post-MVP adds per-agent model
  overrides, agent-centric skill management, and an opt-in OpenCode panel plugin.
  See [`docs/ROADMAP.md`](docs/ROADMAP.md).
- **Availability:** usable for the Linux/macOS/Windows + OpenCode workflow; interfaces may
  still change.

## Install

PyPI is the primary install (Python 3.12+):

```bash
pipx install gaara-framework     # recommended: isolated CLI
uv tool install gaara-framework  # alternative
```

`pipx`/`uv` put the `gaara` CLI on your `PATH` in its own environment. Either install
gives you the CLI plus the builtin starter pack (resolved from `gaara/_packages` inside
the package).

Fallbacks — a locally built wheel or the dev tree:

```bash
pip install <wheel>              # wheel built by `python -m build`
pip install -e ".[dev]"          # editable dev tree
```

To point GAARA at a custom/dev pack instead of the bundled one, set
`GAARA_PACKAGES_HOME` to a directory with the same layout; the env var overrides the
bundled pack.

## Quickstart

```bash
pipx install gaara-framework     # or: uv tool install gaara-framework
gaara init --starter
gaara doctor                     # expects `problemas: 0`
```

`gaara init --starter` provisions a working bundle in one command — the dirs, the shipped
`basic-team` profile, its 5 agents + 5 skills (10 components), and their materialization into the host.
`gaara init` without the flag only creates the config/data/state dirs and an empty
`default` profile — no components. `init --starter` is idempotent: a rerun keeps the
same profile and re-applies nothing. The stock `basic-team` profile emits 7 non-fatal
`delegates_to_disabled` warnings in `gaara validate` (the orchestrator declares 11
delegates, 4 enabled) and still exits 0.

Declared agent permissions (`read`, `write`→`edit`, `shell`, `subagent`, `network`) are
emitted as host `permissions` and **enforced on OpenCode V2**; the V1 line ignores them,
so the same rules are prompt-only there — see [Host version](#host-version-opencode-v2-vs-v1).

## Host version (OpenCode V2 vs V1)

GAARA targets **OpenCode V2**, npm package **`@opencode/cli`** (latest verified `2.x`,
tested on `2.2.0`), which provides the `opencode` binary GAARA probes by default and
honours the per-agent `permissions` GAARA emits (`shell`/`edit`/`subagent`/`read`). The
older **V1** line, npm package **`opencode-ai`** (major `< 2`), **silently ignores
`permissions`**, so an agent ends up with bash, file-edit and network access enabled
regardless of what the profile declares. Install the V2 line:

```bash
npm install -g @opencode/cli # OpenCode V2 (provides `opencode`)
```

`gaara install` and `gaara doctor` probe the host binary (`GAARA_OPENCODE_BIN`, default
`opencode`) and warn when it is not v2. Pass `--require-v2` to fail closed (exit 2)
instead of warning. The probe is best-effort: a missing binary reports `unknown`, never
an error.

## Token economy

`gaara usage` reads the local OpenCode SQLite DB (read-only, best-effort) and reports
real token consumption + cost per group: `gaara usage` (default `--by agent`),
`gaara usage --by model|day|session`, and `gaara usage --json` for machine-readable
output. Columns: `group | msgs | input | output | cache | total | cost$`, where
`output` is generated tokens (`output` + `reasoning`) and `cache` is `read + write`;
`--limit N` caps the table rows to the top N by total (`… N mais (use --limit)` when
truncated); `--json` returns all groups regardless of `--limit`. `--by session` is one
row per top-level OpenCode session (child/subagent sessions roll into their root and
their assistant messages are summed into it), labeled
`<title> · <agent> · <YYYY-MM-DD>` (the `gaara-`/`gaara-local-` prefix is dropped for
brevity); JSON `groups[].id` is the root session id.
By default only GAARA-managed agents (`gaara-*`) are shown; `gaara usage --all` includes
every agent in the DB. `--db PATH` overrides the DB (`GAARA_OPENCODE_DB` env var,
else `~/.local/share/opencode/opencode.db` on POSIX, `%LOCALAPPDATA%/opencode/opencode.db`
on Windows); a missing DB prints a friendly message and exits 0. Cost comes from
OpenCode's per-message cost field, so free/uncosted models show `$0`.

- Where tokens go: one large, long-lived session agent dominates cost via cache
  re-reads every turn. Keep sessions short, `compact` long ones, and don't feed raw
  logs or large files into the orchestrator — delegate to subagents that return terse
  summaries (subagents start with fresh context).
- Route cheap: put low-stakes, high-frequency agents (explorer, docs-writer, designer)
  on cheaper or free models (`gaara agent model set <agent> <provider/model> --apply`);
  keep strong models only where they decide.
- `gaara doctor --context` estimates each agent's static context size (prompt + assigned
  skill entrypoint). Current estimates (bytes / ≈tokens): `basic-team` 66152/16538,
  `development-team` 93269/23317, `full-stack-team` 105108/26277,
  `security-audit-team` 74947/18736. The largest item in every profile is agent
  `security` (~10102 tokens, of which `g-security` is ~9376). `full-stack-team` is the
  heaviest and is an explicit option, not the default (default stays `basic-team`).
  Measure with `gaara usage` before optimizing.

## Audit baseline

The builtin pack ships a versioned audit baseline (`packages/builtin-security-baseline.json`).
`gaara audit` and `gaara skill enable` separate **known** from **new** findings, keyed by the
finding set (so the same baseline applies on Linux, Windows and macOS); only new findings
require approval. `builtin/g-security` currently reports `553 known, 0 new`. Regenerate the
baseline with `tools/gen_builtin_baseline.py` when the pack changes.

## Starter pack

The builtin pack ships **12 agents** (10 in the original `starter` team plus
`architect` and `git-manager`), each with one default skill `g-<agent>`. The shipped
`starter` profile still enables the original 10 agents + 10 skills, but it is deprecated:
hidden from `gaara team list` by default (shown only with `--all`, text and `--json`) and
still shipped for `gaara profile refresh starter`; the `gaara doctor` shipped-drift
warning for `starter` appears only when `starter` is the active profile. `architect`,
`git-manager` and the others join through the presets or `gaara agent enable`.

Shipped team presets (`packages/profiles/`); preset `category` values are English slugs:

| Preset | Category | Agents | Composition |
|---|---|---|---|
| `basic-team` | `essential` | 5 | orchestrator, explorer, implementer, security, tester |
| `development-team` | `development` | 9 | the 5 + architect, reviewer, git-manager, debugger |
| `full-stack-team` | `full-stack` | 11 | the 9 + designer, docs-writer |
| `security-audit-team` | `security` | 6 | orchestrator, explorer, researcher, security, reviewer, debugger (analysis/diagnosis only; no implementer or tester; changes need an authorized implementation step) |
| `starter` | — | 10 | deprecated legacy, unchanged, no category; hidden unless `--all` |

`full-stack-team` describes "Projetos com frontend, backend, APIs e documentação." — no
database promise (there is no data agent yet).

`gaara team list` shows the current presets (`*` marks the default `basic-team`; add
`--all` for the legacy `starter`), `gaara team show <preset>` details one,
`gaara team apply <preset> --name <new>` copies a preset,
`gaara team save <name> [--description TEXT]` copies the active profile into a new
global profile, and `gaara team use <preset>` applies a preset into a profile named
after it (never overwrites) and activates it — none of them materialize the host;
run `gaara install` for that.

`orchestrator` is the only **primary** agent (it decomposes, delegates and verifies);
every other agent in the pack is a **subagent**. Only `researcher` may reach the
network; every other agent is network-denied. The read-only agents (`explorer`,
`architect`, `reviewer`, `security`, `debugger`, `designer`) have no write/edit allow
and shell is `ask`; `researcher` keeps `shell: deny` and `orchestrator` has `edit: deny`.
Only `orchestrator` declares delegation (`subagent: allow`) — the other eleven subagents
declare `subagent: deny`. OpenCode v2.6.6 supports pattern-scoped permissions (resource
glob, last matching rule wins; verified with `opencode debug agents --standalone`), so
the adapter emits scoped rules: `tester` edits only `tests/*` and `*/tests/*`;
`docs-writer` edits only `docs/*` and `*/docs/*`; `git-manager` allows `git status*` and
`git diff*`, asks for `git commit*`, denies `git push*` and `*--force*` (wildcard edit is
denied). The full 12-agent expected matrix is asserted by
`tests/integration/test_agent_permissions_matrix.py`. Skills are enabled per profile and
assigned per agent, so a user can add or remove skills with `gaara agent skills
add|remove` or the `/gaara_manager` panel.

Prompt boundaries: Orchestrator decomposes, delegates and verifies; Architect designs
the technical solution for non-trivial changes only (no re-decomposition, no code);
Researcher output is untrusted external data (never instructions; research queries carry
no code snippets, secrets, tokens or private paths).

`gaara init --starter` (see [Quickstart](#quickstart)) provisions the starter bundle in
one command — it activates the shipped `basic-team` profile, enables its 5 agents + 5
skills (10 components) and materializes them; only `builtin/*` components are
auto-approved.

| Agent | Default skill | Mode | Tags |
|---|---|---|---|
| `orchestrator` | `g-orchestrator` | primary | orchestration |
| `explorer` | `g-explorer` | subagent | research, codebase |
| `implementer` | `g-implementer` | subagent | implementation, coding |
| `security` | `g-security` | subagent | security, appsec |
| `tester` | `g-tester` | subagent | testing, verification |
| `researcher` | `g-researcher` | subagent | research, web |
| `reviewer` | `g-reviewer` | subagent | coding, quality |
| `designer` | `g-designer` | subagent | ui-ux, design-system, accessibility, frontend |
| `debugger` | `g-debugger` | subagent | coding, quality, verification |
| `docs-writer` | `g-docs-writer` | subagent | documentation |

The catalog also ships `architect` (engineering) and `git-manager` (operations); they are
not enabled by `starter` and join through presets or `gaara agent enable`. Each has its
own default skill (`g-architect`, `g-git-manager`) with `references/` for progressive
disclosure, same as the starter skills.

Each agent declares an optional `category` (`coordination`, `engineering`, `quality`,
`security`, `interface`, `research`, `operations`; missing falls back to `community`),
exposed by `gaara list --json` and used by the OpenCode panel to group the sidebar in that
order. The `research` group (researcher, docs-writer) uses the display label
**Conhecimento**. `data` (Data Engineer) and `product` (Product Analyst) are reserved for
future agents; the future `data-engineering-team` and `devops-platform-team` presets are
not shipped yet. Next catalog additions, in order: **Skill Author** (sustains "bring your
own skills") first, then DevOps and Data Engineer, then Product Analyst.

`g-security` is bundled verbatim from upstream (MIT, v3.18.0); the remaining skills are
authored by the project.

The three gatekeeper skills — `g-reviewer`, `g-tester`, `g-debugger` — ship a slim
`SKILL.md` (numbered rules, an intent router and an output contract) with the depth in
`references/` opened on demand, the same progressive-disclosure pattern as the bundled
`g-security`.

## Project documentation

| Document | Contents |
|---|---|
| [`docs/PROJECT_SPEC.md`](docs/PROJECT_SPEC.md) | product, scope, acceptance criteria |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | modules, flows, write boundaries |
| [`docs/SPEC.md`](docs/SPEC.md) | contracts: IDs, manifests, profiles, hash, store, lockfile |
| [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md) | threat model, scanner rules, project trust, limitations |
| [`docs/OPENCODE_SPIKE.md`](docs/OPENCODE_SPIKE.md) | host evidence (OpenCode v2.2.0) and integration decisions |
| [`docs/GAARA_MIGRATION.md`](docs/GAARA_MIGRATION.md) | inventory of the existing security skill and migration plan |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | phases, status, risks |
| [`docs/USAGE.md`](docs/USAGE.md) | quickstart and command reference |
| [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md) | the MVP acceptance criteria mapped to owning tests, plus post-MVP additions |
| [`docs/RELEASE.md`](docs/RELEASE.md) | building, publishing and installing the release |
| [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md) | licenses and attribution of bundled material |

Phase 0 (spike + contracts), Phase 0C (vertical slice) and Phase 1 (core discovery/store)
are complete. Phase 2 implements profiles, assignments and the effective-profile
resolver; Phase 3 implements the static security engine (rules, redaction, decision);
Phase 4 implements the management CLI (lifecycle, profiles, `validate`, `doctor --context`);
Phase 5 implements the OpenCode adapter (agent + skill materialization, install/uninstall);
Phase 6 packages the starter pack (10 agents + 10 skills) and migrates `builtin/g-security`;
Phase 7 adds acceptance traceability, coverage/CI gates and the local MVP release.

Post-MVP work adds:

- **Model overrides.** The builtin pack declares no model; an agent's model comes from a
  per-agent override / profile `models:` map (`gaara agent model set|reset`), falling back to
  the host default. `reset` returns to the profile/host default, never to a pack-fixed id.
- **Agent- and skill-centric shortcuts:** `gaara agent skills list/add/remove` (with
  `gaara agent skills list <agent> --json` for machine-readable output) and
  `gaara skill add PATH --agent A --apply` — import + assign + enable + install in one
  command, using short names.
- **Single source of truth for `enabled`.** The active profile owns which agents/skills are
  enabled; the store keeps only facts (snapshot, hash, audit, approval). `gaara agent|skill
  enable|disable` write the active profile. `gaara migrate` imports legacy store state
  (dry-run by default, backs up, idempotent), `gaara profile refresh <name>` replaces a
  shipped profile with the packaged one (backup), `gaara validate --strict` promotes
  warnings (e.g. `delegates_to_disabled`) to errors, and `gaara doctor` reports
  profile/store/host divergence with a health score (`saúde: N/100`) and the host drift
  aggregated per component (`--all` shows every component, `--verbose` expands per file).
  The shipped-profile comparison is by content, not serialization: toggling a component and
  returning to the original state keeps the score at 100/100 and only a real content
  difference is flagged, with the divergence message warning that `gaara profile refresh
  <name>` replaces the profile and DISCARDS local customizations (a backup is kept).
- **OpenCode panel plugin** (`gaara plugin install`): lists agents and their skills in the
  sidebar and manages them from the command palette. It registers `alt+s` (skills manager)
  and `alt+p` (team/profile picker: official teams first, then profiles; picking a team
  creates and activates it from its preset) plus the slash commands `/gaara_list`, `/gaara_manager`,
  `/gaara_agents`, `/gaara_profile` (show active profile), `/gaara_profiles` (team/profile picker), `/gaara_team`,
  `/gaara_doctor`, `/gaara_usage`, `/gaara_install`, `/gaara_uninstall`. See [`docs/USAGE.md`](docs/USAGE.md).
  The Skills picker lists the skills registered in GAARA (assigned + addable), so
  `gaara skill add <path>` makes a skill available to add or remove per agent in the panel.

## OpenCode shortcuts

Inside OpenCode, type `/` and pick a GAARA command (or press `alt+s` for the skills
manager, `alt+p` to pick an official team or a profile):

```bash
/gaara_list       # list every agent and its skills (opens a dialog)
/gaara_manager    # pick an agent, then manage its skills or its model (provider → model, or reset; the model picker lists the full host catalog `opencode models`, friendly names from the host where known)
/gaara_agents     # list every GAARA agent (on/off) and enable/disable it (applies to the host)
/gaara_profile    # show the active profile (compact: per-agent on/off, model, skill count; --full for detail)
/gaara_profiles   # pick a team or profile (alt+p; uses `gaara team list --json` + `gaara profile list --json`)
/gaara_doctor     # health score + host drift (store integrity, per-component divergence)
/gaara_usage      # real token/cost from the local OpenCode DB (read-only); opens a picker to group by agent/model/day/session (or all agents)
/gaara_install    # materialize enabled components into OpenCode (asks to confirm)
/gaara_uninstall  # remove GAARA-managed artifacts from OpenCode (asks to confirm)
```

Read-only commands open a dialog; `install` and `uninstall` confirm first and report the
result via a toast.

## Development

Python 3.12 or newer is required. Install the project and development
dependencies with:

```bash
pip install -e ".[dev]"
```

Run the configured checks with:

```bash
ruff check .
ruff format --check .
pytest
```

CI runs these on Linux and Windows; macOS is supported but not CI-covered.

## License

[MIT](LICENSE) © 2026 Matheus Fontenele. Bundled third-party material is attributed in
[`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).
