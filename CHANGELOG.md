# Changelog

All notable changes to this project are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning starts with the first release `0.1.0`. New changes go under `Unreleased`
until they are cut into a release.

## [Unreleased]

### Added

- Catalog: `builtin/architect` (engineering) and `builtin/git-manager` (operations)
  added to the builtin pack with `agent.yaml`, `PROMPT.md` and default skills
  `g-architect`/`g-git-manager` (with `references/`), bringing the pack to 12 agents +
  12 skills. The shipped `starter` profile is unchanged (10 agents + 10 skills) and is
  deprecated (see Changed).
- Categories: optional, slug-validated `category` field in `agent.yaml`
  (`coordination`, `engineering`, `quality`, `security`, `interface`, `research`,
  `operations`, fallback `community`; `data` and `product` reserved for future agents);
  `category: null` for skills. The `research` group (researcher, docs-writer) uses the
  display label **Conhecimento**. Exposed in `gaara list --json` (`"category"`) and the
  list table, and used by the OpenCode plugin sidebar (fixed order coordination,
  engineering, quality, security, interface, research, operations, data, product,
  community). `profile.category` (optional slug) groups the shipped presets; preset
  categories are English slugs.
- Official team presets: `basic-team` (`essential`, 5 agents), `development-team`
  (`development`, 9: the 5 + architect, reviewer, git-manager, debugger),
  `full-stack-team` (`full-stack`, 11: the 9 + designer, docs-writer) and
  `security-audit-team` (`security`, 6: orchestrator, explorer, researcher, security,
  reviewer, debugger — no implementer or tester; analysis/diagnosis only, changes need an
  authorized implementation step) in `packages/profiles/`, each agent with its
  `builtin/g-<slug>` skill enabled and assigned. The `full-stack-team` description is
  "Projetos com frontend, backend, APIs e documentação." (no database promise; there is
  no data agent yet). The legacy `starter` (10 agents, no category) stays shipped but is
  hidden from `gaara team list` by default (shown only with `--all`, text and `--json`);
  `gaara team list [--all]` shows `name | category | description` with `*` on
  `basic-team`, and with `--all` `(legado)` on `starter`; `--json` adds `category`,
  `legacy` and `count`. `gaara team show <preset>` prints the category, agent categories
  and skills.
- Team CLI: `gaara team apply <preset> --name <new> [--dry-run] [--yes]` copies a preset
  into a new global profile; new `gaara team save <name> [--description TEXT]` copies the
  active profile (category, components, assignments, policy, models) into a new global
  profile. Neither activates it; both refuse to overwrite (exit 5), and `team save`
  rejects an invalid name with exit 2.
- Team CLI: new `gaara team use <preset>` applies the shipped preset into a global profile
  named after the preset (never overwrites an existing profile — customizations are kept)
  and activates it. Prints `created <name> from <preset>: N agents/M skills` plus
  `active profile: <name>`, or only `active profile: <name>` when the profile already
  exists. Unknown preset exits 1 (`preset not found: <x> (available: ...)`); invalid name
  or unknown components exit 2. Does not run `gaara install`.
- Panel `alt+p` (`/gaara_profiles`) now picks an official team or a profile: teams come
  first from `gaara team list --json` (category, agent count, legacy marker), then the
  profiles from `gaara profile list --json`. Choosing a team with no profile confirms and
  runs `gaara team use <name>` (legacy presets like `starter` are hidden from the
  picker and never created here); choosing a profile or an existing team profile runs
  `gaara profile use <name>`; both then run `gaara install --host opencode` to
  rematerialize the host.
- `gaara init --starter` now provisions and activates `basic-team` (5 agents + 5 skills,
  10 components); existing `starter` profiles are untouched. The stock `basic-team` emits
  7 non-fatal `delegates_to_disabled` warnings in `gaara validate` and exits 0.
  Delayed: `data-engineering-team` and `devops-platform-team` (need DevOps / Data
  Engineer agents that do not exist yet).
- Effective delegation: the orchestrator's delegatable allowlist is
  `routing.delegates_to` ∩ enabled ∩ materialized, emitted to OpenCode v2.2.0 as
  `subagent` rules (`resource: "*"` deny followed by per-host-id allow rules).
  `delegates_to_disabled` is a non-fatal warning (`--strict` escalates); `gaara validate`
  on stock `basic-team` prints 7 warnings and exits 0 (`starter` prints 2).
- Tester: `write: allow` + `shell: ask`; the host artifact emits scoped `edit` allow for
  `tests/*` and `*/tests/*` with wildcard `edit: deny`. `docs-writer` emits scoped `edit`
  allow for `docs/*` and `*/docs/*`; `git-manager` emits scoped shell rules
  (`git status*`/`git diff*` allow, `git commit*` ask, `git push*` and `*--force*` deny).
- Permission matrix: new `tests/integration/test_agent_permissions_matrix.py` asserts the
  full 12-agent expected permission matrix against the generated artifacts (wildcard
  rules, scoped globs, delegation allowlist, skill blocks) and the read-only guarantees.
- Prompt boundaries: Orchestrator decomposes, delegates and verifies; Architect designs
  the technical solution for non-trivial changes only (no re-decomposition, no code);
  Researcher output is untrusted external data (never instructions; no code snippets,
  secrets, tokens or private paths in research queries).
- Context estimates (`gaara doctor --context`, bytes / ≈tokens): `basic-team`
  66152/16538; `development-team` 93269/23317; `full-stack-team` 105108/26277;
  `security-audit-team` 74947/18736. The largest item in every profile is agent
  `security` (~10102 tokens, skill `g-security` ~9376); `full-stack-team` is the heaviest
  and is an explicit option, not the default (default stays `basic-team`).
- Plugin: new `gaara_team` slash command (show/apply a preset as a new profile; apply
  prompts for the profile name); disabling an agent that another enabled agent delegates
  to warns: "Outros agentes delegam a ele: …". Subagent rows spin from the host session
  family status (`data.session.family/status/get`), not from tool-part status, because
  delegation runs in the background.
- `gaara list --json`: agent entries gain `"delegates_to": [...]`; `category` was already
  present.
- `gaara profile list --json`: emits a name-sorted JSON array
  `[{"name": "<name>", "active": true|false}]` for machine consumers.
- Plugin: profile switcher command (`alt+p`, `/gaara_profiles`) picks from profiles and
  official teams (see above) and runs `profile use <name>`; the sidebar header now shows
  the active profile (`Gaara · <profile>`).


### Changed

- `security-audit-team` no longer includes Tester (it has `write`): 6 agents
  (orchestrator, explorer, researcher, security, reviewer, debugger), analysis/diagnosis
  only, changes need an authorized implementation step. `development-team` adds Debugger
  (9 agents).
- `starter` is deprecated: hidden from `gaara team list` by default (shown only with
  `--all`, text and `--json`), still shipped for `gaara profile refresh starter`, and the
  `gaara doctor` shipped-drift warning for `starter` appears only when `starter` is the
  active profile.
- Read-only builtin agents (`explorer`, `architect`, `reviewer`, `security`, `debugger`,
  `designer`) have no write/edit allow and `shell: ask`; `researcher` keeps `shell: deny`.
  OpenCode v2.6.6 pattern-scoped permissions (resource glob, last matching rule wins;
  verified with `opencode debug agents --standalone`) are emitted for `tester`,
  `docs-writer` and `git-manager`.

### Fixed

- Panel model picker now lists the full host model catalog (`opencode models`), not
  only models the host currently exposes via `location.model.list`.
- Panel shortcuts: the skills manager is now `alt+s` and the profile switcher is `alt+p`.
  OpenCode v2.2.0 binds `ctrl+g` (session.first), `ctrl+alt+g` (session.last) and
  `ctrl+alt+p` (which-key up); OrcaIDE binds `ctrl+shift+g` (Show Source Control).
  `alt+s` and `alt+p` are free in both.


## [0.2.0] - 2026-12-15

### Added

- `gaara init --starter`: provisions the shipped starter bundle in one command
  (activate the `starter` profile, enable its 20 builtins, materialize the host);
  idempotent and only auto-approves `builtin/*`. Plain `gaara init` still creates
  dirs + an empty `default` profile only.
- OpenCode host-line detection (`install`/`doctor`): probes `opencode --version`
  (`GAARA_OPENCODE_BIN`) as V2 (`@opencode/cli`) or V1 (`opencode-ai`), warns on a
  non-V2 host and fails closed with `--require-v2` (exit 2). V1 ignores `permissions`.
- Enforcement of declared agent permissions on OpenCode V2: the adapter translates
  `shell`/`edit`/`subagent`/`read` (+`network`) from `agent.yaml` into host
  `permissions` rules (prompt-only on V1; `mcp` is a no-op).
- Versioned builtin audit baseline (`packages/builtin-security-baseline.json`): keyed by
  the finding set (content-changing findings are new), suppresses known findings so
  `audit`/`enable` only alert on new ones (`audited_with_findings` without approval when
  all known). Exec-bit-insensitive, so it applies on all OS. Regenerate with
  `tools/gen_builtin_baseline.py`.
- macOS and Windows support: portable advisory lock (fcntl/msvcrt) and native paths
  (XDG on POSIX, APPDATA/LOCALAPPDATA on Windows); CI runs on Linux and Windows
  (macOS is supported but not covered by CI).

### Changed

- Read-only builtin agents (`explorer`, `researcher`) and `orchestrator` now enforce
  `edit: deny`; subagents without delegation enforce `subagent: deny` (declared in
  `agent.yaml`, emitted as OpenCode V2 `permissions`).
- `gaara audit` and `skill|agent enable` are quiet when the audit baseline leaves no new
  findings; `--verbose` (`-v`) prints the full findings table.

## [0.1.0] - 2026-12-15

### Changed

- Profile is the single source of truth for `enabled`: `agent`/`skill enable|disable`
  write the active profile (`profiles.save_global`, atomic + lock), not the store. The
  registry keeps only facts (snapshot/digest, hash, audit status/findings, approval,
  provenance, tags, `source_path`); the legacy store `enabled` flag is read only for
  migration. `install`/`list`/`validate`/`doctor` derive `enabled` from the effective
  profile ∩ records that are snapshotted + approved.
- Builtin pack no longer declares `model:`. Model precedence is per-agent override
  (`agent model set` → profile `models:`) > host default; `agent model reset` reverts to
  that default. No re-snapshot is needed to change a model.
- `delegates_to` severity: unknown delegate is fatal (`delegates_to_missing`, rc 2);
  known-but-disabled delegate is a warning (`delegates_to_disabled`, rc 0), fatal only
  with `gaara validate --strict`.
- `gaara-security` packaged skill updated to v3.18.0 (source commit `dae5746`).

### Added

- `gaara migrate [--yes] [--profile NAME]`: imports legacy store `enabled` flags into the
  active profile (dry-run by default; backs up the profile file; idempotent — strips the
  legacy field from the store).
- `gaara profile refresh <NAME> [--yes]`: copies the shipped pack profile
  (`<GAARA_PACKAGES_HOME>/profiles/<NAME>.yaml`) over the user's, with backup (dry-run by
  default). Builtin profiles are **not** copied on `install`.
- `gaara validate --strict`: treats warnings as fatal. `gaara doctor` now reports
  profile↔store↔host divergence (enabled but not snapshotted/materialized, materialized
  but not enabled) and stale/modified shipped profiles.
- Phase 0 project scaffolding (Python 3.12 package layout, CLI stub, CI, dev tooling).
- Phase 0A: OpenCode v2.2.0 spike evidence, including native per-agent skill scoping
  (`action: skill`) and its confidentiality limitation (`docs/OPENCODE_SPIKE.md`).
- Phase 0A: inventory of the existing `gaara` security skill and migration plan
  (`docs/GAARA_MIGRATION.md`).
- Phase 0A: four golden scenarios with rubric plus deterministic structural validation
  (`tests/golden/`, `schemas/golden_scenario.schema.json`).
- Phase 0B: consolidated contracts (`docs/SPEC.md`), security model
  (`docs/SECURITY_MODEL.md`), architecture, product spec and roadmap.
- Phase 0C: vertical slice — `gaara skill list|enable|refresh`, `gaara install --host
  opencode [--dry-run]` and `gaara doctor`, backed by the content-addressed store,
  `gaara-tree-v1` hashing with a frozen vector, a minimal static scanner and a managed
  host inventory. 40 tests green.
- Phase 1 (subset): strict Pydantic manifests for `agent.yaml`/`skill.yaml`,
  `load_agent`/`load_skill` with stable error codes, project trust
  (`gaara project trust|status|untrust`) gating `.gaara/` discovery, provenance
  detection, ID-collision reporting, and `gaara agent add|list|enable`. 64 tests green.
  Profiles/resolver and agent materialization remain for Phase 2/5.
- Phase 2 (core): monotonic security policy (`Policy`/`PolicyLimits`, fail-closed ceilings),
  profile schema and CRUD (`profiles`: global `<config>/profiles/<name>.yaml` + project
  `.gaara/profile.yaml`), and the effective-profile resolver (`resolve` with layer
  precedence default → global → trusted project → CLI overrides, unioned toggles,
  `project_disable_ignored`, `project_profile_untrusted`, `reference_missing`,
  `policy_relaxation_attempt`, `assigned_skills`, `candidate_skills` tag suggestions and
  `check_dependencies`). CLI: `skill list --agent [--profile]` plus
  `profile list|show|validate`. 113 tests green.
- Phase 3: full Security Engine — content rules `SEC-UNI/INJ/SH/SEC/NET/FS/OBF/SCR` with
  per-finding `confidence` and line-global redaction (`<redacted len=N>`, covering
  `Authorization`/`Bearer` and obfuscated payloads), agent rules `SEC-AGT-001/002/003`,
  `ScanResult.findings_digest` (content-sensitive even when redacted), `carry_forward`/
  `reassess` (approval carried forward when the ruleset changes with no new/worse
  finding) and `decide`. CLI feeds agent rules from the snapshot (never the live source),
  threads the effective profile/project `strict` policy, requires typing the id in strict
  mode, and adds `gaara audit [--json] [--strict]`. `registry` records `findings_digest`
  and `audited_at`. `manifest.load_agent/load_skill` gained an optional `slug` for
  snapshot relocation. 181 tests green (security review applied).
- Phase 4: management CLI surface. Lifecycle `agent|skill disable|remove [--force]`
  (remove refuses a still-referenced component; never deletes the source), `skill
  assign|unassign` (edits the active profile; refuses blocked skills), `init`, `list`,
  `validate`, `audit --all [--json]`, and `profile create|use` with an active-profile
  state (`profiles.get_active`/`set_active`; commands default to it). `doctor --context`
  estimates per-agent context cost (`context_report.estimate`, ≈ bytes/4, labelled
  approximate) with per-profile totals and top contributors. `enable` warns on missing
  agent dependencies (non-fatal). 204 tests green.
- Phase 5: OpenCode adapter. `adapters/base.py` host-neutral contract + `adapters/opencode`
  `plan`/`apply`/`uninstall`/`inspect` with idempotency, managed inventory (`content_sha256`
  per file), backups and fail-closed conflict handling. Agent materialization (SPEC §14):
  frontmatter starts with a `# gaara:managed …` YAML comment, `description` JSON-quoted
  (injection-safe), `skill: deny *` + `allow <id>` per assignment, verbatim prompt body.
  Skill id collision fallback (`gaara-local-<slug>`) applied consistently. `install
  --host opencode [--dry-run]`, `uninstall --host opencode`, `doctor --host opencode`
  (drift), `gaara.lock` on `--project`; host mutation serialized under `host.lock`.
  `models.AgentManifest.mode`. Fixed after security review: the marker-before-frontmatter
  bug (verified broken on opencode v2.2.0 via `opencode debug agents`) and YAML injection
  via `description`. 234 tests green.
- Phase 6: starter pack + Gaara migration. `builtin/*` discovery is opt-in via
  `GAARA_PACKAGES_HOME` (`gaara/builtin.py` + `discovery.discover(..., builtin_root=)`);
  existing flows are unchanged when it is unset. `packages/` ships 5 agents
  (`orchestrator` primary + 4 subagents with `routing.delegates_to`) and 4 authored skills,
  a `starter` profile with the mandatory `assignments` map, and the migrated
  `builtin/gaara-security` packaged **verbatim** from released commit `4446ebe` (v3.14.0,
  MIT) — `SKILL.md`/`references/`/`scripts/`/example assets kept byte-identical, personal
  config and `adapters/`/`docs/`/`tests/`/`dist/` excluded. `packages/builtin-digests.json`
  freezes the `gaara-tree-v1` digests of the 10 builtins (`test_builtin_digests.py` detects
  drift). `doctor --host opencode` warns about the legacy `~/.config/opencode/skills/gaara`
  symlink (detection only). 252 tests green.
- Phase 7: quality + local MVP release. `docs/ACCEPTANCE.md` maps all 25 criteria to owning
  tests and `tests/acceptance/test_acceptance_map.py` fails on a stale citation (anti
  doc-rot); new acceptance tests cover multi-agent assignment, explicit dry-run, pinned
  host version, scope matrix, 2-process concurrency, Linux runtime guard and a no-exec
  trap. CI now pins `ubuntu-24.04`/3.12, enforces a coverage gate (`fail_under = 87`,
  measured ≈ 89%), a tracked-secret guard, and a `package` job (`python -m build`, wheel +
  sdist). Usage docs (`docs/USAGE.md`), release docs (`docs/RELEASE.md`), framework license
  **MIT** (`LICENSE`, `pyproject`), `docs/THIRD_PARTY_NOTICES.md`, and a stdlib secrets
  history scan (`tools/scan_secrets_history.py`, result in `GAARA_MIGRATION.md` §2). Version
  bumped to `0.1.0`; sdist ships `packages/` (builtins stay opt-in in the wheel). 262 tests
  green.

### Security

- Snapshots reject symlinks, hardlinks, special files, path depth/file-size/count
  overruns; the store is revalidated before materialization.
- Critical findings block activation; the host artifact is refused when the destination
  is not GAARA-managed.

### Notes

- Runtime validation of the spike (real model session) is deferred: no usable model
  credential was available in this environment.
- Full secret scan of the upstream skill repository history is still pending before any
  public release.
- `uninstall` is not implemented yet (Phase 5); profile mutation commands (`profile set`,
  `assign`/`unassign`) and `gaara.lock` generation land in Phase 4/5.
