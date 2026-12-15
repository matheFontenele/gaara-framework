"""Regenerate ``packages/builtin-digests.json`` from the current builtin pack.

Deterministic: discovers the builtin components exactly as the test path does
(``gaara.discovery.discover`` with ``GAARA_PACKAGES_HOME`` set) and records each
component's ``gaara-tree-v1`` snapshot digest. Run from the repo root:

    GAARA_PACKAGES_HOME=packages .venv/bin/python tools/gen_builtin_digests.py

The frozen vector is consumed by ``tests/integration/test_builtin_digests.py``.
"""

from __future__ import annotations

import json
import os

from gaara import builtin, discovery
from gaara.paths import Paths
from gaara.store import snapshot


def main() -> None:
    root = builtin.package_root()
    if root is None:
        raise SystemExit("no builtin pack root: set GAARA_PACKAGES_HOME to the pack dir")
    os.environ.setdefault("GAARA_PACKAGES_HOME", str(root))

    paths = Paths.resolve()
    paths.ensure()

    result = discovery.discover(paths)
    digests: dict[str, str] = {}
    for candidate in result.candidates:
        if not candidate.id.startswith("builtin/"):
            continue
        digests[candidate.id] = snapshot(candidate.source_path, paths).digest

    payload = {component_id: digests[component_id] for component_id in sorted(digests)}
    out = root / "builtin-digests.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out} — {len(payload)} component(s)")


if __name__ == "__main__":
    main()
