# Changelog

All notable changes to this project are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning has not started; entries stay under `Unreleased` until the first release.

## [Unreleased]

### Added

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
- `uninstall` and project trust are not implemented yet (Phase 1/5).
