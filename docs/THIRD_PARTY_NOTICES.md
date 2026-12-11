# Third-Party Notices

This file records the third-party material bundled in the GAARA Framework and
the attribution obligations that come with it. It is part of acceptance
criterion 25 (license, attribution, history and secrets reviewed before a
public release — see `docs/PROJECT_SPEC.md` §6 and `docs/GAARA_MIGRATION.md` §2).

## Framework license — MIT

The framework is released under **MIT** (see the top-level `LICENSE`, and the
`license` field in `pyproject.toml`): © 2026 Matheus Fontenele. MIT is compatible
with the bundled GAARA Security skill (also MIT). This resolves plan §18 item 14
("Licença do framework e compatibilidade com a skill Gaara e materiais de
terceiros") for the MVP; the remaining public-release blockers are the
NVD/DVWA terms noted below.

## Bundled material

### GAARA Security skill

- Location: `packages/skills/gaara-security/`
- Origin: `matheusFontenele/gaara-skill` (git `dae5746`, tag `v3.18.0`)
- Packaging: copied **verbatim** from the released commit (`git archive` of that
  tree, not the moving working tree); the skill is not modified.
- License: MIT, © 2026 Matheus Fontenele.
- Full text: `packages/skills/gaara-security/LICENSE`; origin details:
  `packages/skills/gaara-security/NOTICE.md`.

The MIT license requires that the copyright notice and permission notice are
included in all copies or substantial portions of the skill. The `LICENSE` file
inside the skill directory travels with the package and satisfies this.

### NVD-derived CVE advisories

- Location: `packages/skills/gaara-security/references/advisories/*.json`
- Nature: CVE advisory data derived from NVD (National Vulnerability Database),
  bundled as part of the original skill.
- Status: **redistribution terms not yet verified.** NVD-derived data carries its
  own terms/attribution expectations; these must be checked before a public
  release of the framework. Tracked as a publication blocker in
  `docs/GAARA_MIGRATION.md` §2.

## Explicitly excluded material

- **DVWA-derived baselines** (`docs/baseline/` in the source skill) are **not**
  bundled in this framework. The vendored snapshot excludes them, which removes
  the attribution obligation that would otherwise apply to that content. See the
  inclusion table in `docs/GAARA_MIGRATION.md` §3.1.
