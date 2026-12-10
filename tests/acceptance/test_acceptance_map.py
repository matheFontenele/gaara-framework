"""Traceability guard: every `path::test` cited in docs/ACCEPTANCE.md must exist.

Prevents the acceptance map from rotting when tests are renamed or removed. This does
not execute the referenced tests; it only proves the citation points at a real test
function on disk. Criterion 24/25 rows carry no `::test` token (they reference CI and
docs), so they are intentionally not matched here.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ACCEPTANCE = ROOT / "docs" / "ACCEPTANCE.md"

NODE_RE = re.compile(r"([A-Za-z0-9_./-]+\.py)::([A-Za-z0-9_]+)")


def _cited() -> list[tuple[str, str]]:
    text = ACCEPTANCE.read_text(encoding="utf-8")
    return sorted(set(NODE_RE.findall(text)))


def test_acceptance_doc_exists() -> None:
    assert ACCEPTANCE.is_file(), f"missing {ACCEPTANCE}"


def test_all_25_criteria_are_listed() -> None:
    text = ACCEPTANCE.read_text(encoding="utf-8")
    rows = {int(m) for m in re.findall(r"^\|\s*(\d{1,2})\s*\|", text, flags=re.MULTILINE)}
    missing = set(range(1, 26)) - rows
    assert not missing, f"ACCEPTANCE.md missing criteria rows: {sorted(missing)}"


def test_every_cited_test_node_exists() -> None:
    cited = _cited()
    assert cited, "ACCEPTANCE.md cites no test nodes"
    broken: list[str] = []
    for rel_path, name in cited:
        target = ROOT / rel_path
        if not target.is_file():
            broken.append(f"{rel_path} (missing file)")
            continue
        if f"def {name}(" not in target.read_text(encoding="utf-8"):
            broken.append(f"{rel_path}::{name} (missing def)")
    assert not broken, "stale acceptance citations:\n" + "\n".join(broken)
