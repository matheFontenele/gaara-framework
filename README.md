# GAARA Framework

GAARA is a local-first agent and skill manager for organizing reusable
agent configurations and skills on a developer's machine.

The project is intended to help developers discover, resolve, and manage
agent and skill packages in a consistent way, while keeping project data
local by default.

## MVP scope

- **Platform:** Linux-only MVP.
- **Initial host:** OpenCode first.
- **Status:** Phase 6 (core) — discovery/store, profiles/resolver, security engine, the
  management CLI, the OpenCode adapter, and the starter pack (5 agents + 5 skills) with the
  migrated `builtin/gaara-security`. Remaining: quality + MVP release (Phase 7). See
  [`docs/ROADMAP.md`](docs/ROADMAP.md).
- **Availability:** Not yet ready for end-user use.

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
Phase 6 packages the starter pack (5 agents + 5 skills) and migrates `builtin/gaara-security`;
Phase 7 adds acceptance traceability, coverage/CI gates and the local MVP release.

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
