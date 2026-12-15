"""Regenerate ``packages/builtin-security-baseline.json`` from the current builtin pack.

Deterministic: snapshots each builtin agent/skill exactly as the audit path does,
records the snapshot digest and the sorted ``Finding.normalized`` tuples, and writes a
stable, keyed JSON file. Run from the repo root with ``GAARA_PACKAGES_HOME=packages``:

    GAARA_PACKAGES_HOME=packages .venv/bin/python tools/gen_builtin_baseline.py

Only components with at least one finding get an entry. See
docs/planning/2026-12-15-onboarding-e-enforcement-plan.md (Lote 4 / D5).
"""

from __future__ import annotations

import json
import os

from gaara import builtin, manifest, security
from gaara.models import Kind
from gaara.paths import Paths
from gaara.store import snapshot


def main() -> None:
    root = builtin.package_root()
    if root is None:
        raise SystemExit("no builtin pack root: set GAARA_PACKAGES_HOME to the pack dir")
    os.environ.setdefault("GAARA_PACKAGES_HOME", str(root))

    paths = Paths.resolve()
    paths.ensure()

    groups = (
        (Kind.agent, builtin.agent_dirs(root)),
        (Kind.skill, builtin.skill_dirs(root)),
    )
    components: dict[str, dict] = {}
    for kind, directories in groups:
        loader = manifest.load_agent if kind is Kind.agent else manifest.load_skill
        for directory in directories:
            slug = directory.name
            snap = snapshot(directory, paths)
            try:
                meta = loader(snap.path, slug=slug)
            except manifest.ManifestError:
                meta = None
            result = security.scan_component(
                snap.path, kind=kind, manifest=meta.manifest if meta else None
            )
            if not result.findings:
                continue
            findings = sorted({finding.normalized for finding in result.findings})
            components[f"builtin/{slug}"] = {
                "digest": snap.digest,
                "findings": [list(item) for item in findings],
            }

    payload = {
        "schema_version": 1,
        "components": {key: components[key] for key in sorted(components)},
    }
    out = root / "builtin-security-baseline.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    total = sum(len(entry["findings"]) for entry in components.values())
    print(f"wrote {out} — {len(components)} component(s), {total} finding(s)")


if __name__ == "__main__":
    main()
