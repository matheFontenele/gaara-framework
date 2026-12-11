# GAARA Framework

GAARA is a local-first agent and skill manager for organizing reusable
agent configurations and skills on a developer's machine.

The project is intended to help developers discover, resolve, and manage
agent and skill packages in a consistent way, while keeping project data
local by default.

## MVP scope

- **Platform:** Linux-only MVP.
- **Initial host:** OpenCode first.
- **Status:** MVP complete (Phases 0–7): discovery/store, profiles/resolver, security
  engine, the management CLI, the OpenCode adapter, and the starter pack (6 agents + 6
  skills) with the migrated `builtin/gaara-security`. Post-MVP adds per-agent model
  overrides, agent-centric skill management, and an opt-in OpenCode panel plugin.
  See [`docs/ROADMAP.md`](docs/ROADMAP.md).
- **Availability:** usable for the Linux + OpenCode workflow; interfaces may still change.

The initial work establishes the project structure and development
conventions. Features and interfaces will be specified before they are
implemented.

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
| [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md) | the 25 acceptance criteria mapped to owning tests |
| [`docs/RELEASE.md`](docs/RELEASE.md) | building and installing the local MVP release |
| [`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md) | licenses and attribution of bundled material |

Phase 0 (spike + contracts), Phase 0C (vertical slice) and Phase 1 (core discovery/store)
are complete. Phase 2 implements profiles, assignments and the effective-profile
resolver; Phase 3 implements the static security engine (rules, redaction, decision);
Phase 4 implements the management CLI (lifecycle, profiles, `validate`, `doctor --context`);
Phase 5 implements the OpenCode adapter (agent + skill materialization, install/uninstall);
Phase 6 packages the starter pack (6 agents + 6 skills) and migrates `builtin/gaara-security`;
Phase 7 adds acceptance traceability, coverage/CI gates and the local MVP release.

Post-MVP work adds per-agent model overrides (`agent.yaml` `model:` plus a profile `models:`
map applied at install); agent-centric and skill-centric shortcuts (`gaara agent skills
list/add/remove` and `gaara skill add PATH --agent A --apply` — import + assign + enable +
install in one command, using short names); and an opt-in OpenCode panel plugin (`gaara plugin
install`) that lists agents and their skills in the sidebar and manages them from the command
palette. It registers `ctrl+g` and slash commands (`/gaara_list`, `/gaara_manage`,
`/gaara_profile`, `/gaara_doctor`, `/gaara_install`, `/gaara_uninstall`). See
[`docs/USAGE.md`](docs/USAGE.md).

## OpenCode shortcuts

Inside OpenCode, type `/` and pick a GAARA command (or press `ctrl+g`):

```bash
/gaara_list       # list every agent and its skills (opens a dialog)
/gaara_manager    # pick an agent, then manage its skills or its model (provider → model, or reset)
/gaara_agents     # list every GAARA agent (on/off) and enable/disable it (applies to the host)
/gaara_profile    # show the active profile: agents, skills, assignments, models
/gaara_doctor     # check store integrity and host drift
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

## License

[MIT](LICENSE) © 2026 Matheus Fontenele. Bundled third-party material is attributed in
[`docs/THIRD_PARTY_NOTICES.md`](docs/THIRD_PARTY_NOTICES.md).
