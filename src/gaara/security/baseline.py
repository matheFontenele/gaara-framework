"""Versioned builtin findings baseline (docs/planning/2026-12-15-onboarding-e-enforcement.md, D5).

A baseline pins, per builtin component, the ``Finding.normalized`` tuples it contained.
Suppression is keyed on that finding set: every pinned finding stays suppressed and any
finding that is not in the set is new again. The ``digest`` field is kept as
informational metadata only — it is POSIX-dependent (the exec bit), so it no longer gates
suppression and the baseline applies unchanged on every OS. Never raises: an absent or
malformed file yields ``{}`` and therefore no suppression.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from gaara import builtin

BASELINE_FILENAME = "builtin-security-baseline.json"

Normalized = tuple[str, str, str, str]


def load(path: Path | None = None) -> dict[str, Any]:
    """Read the baseline from *path* (default: the active pack root). Never raises."""
    if path is None:
        root = builtin.package_root()
        if root is None:
            return {}
        path = root / BASELINE_FILENAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def known_for(baseline: dict[str, Any], component_id: str) -> set[Normalized] | None:
    """The normalized tuples suppressed for *component_id*, keyed on the finding set.

    Returns ``None`` when there is no entry or the entry is malformed — in every case
    suppression is off and nothing is hidden. The recorded ``digest`` is informational
    metadata only and does not gate suppression (it is POSIX-dependent).
    """
    components = baseline.get("components")
    if not isinstance(components, dict):
        return None
    entry = components.get(component_id)
    if not isinstance(entry, dict):
        return None
    findings = entry.get("findings")
    if not isinstance(findings, list):
        return None
    return {tuple(item) for item in findings}


def split(findings: list, known: set[Normalized] | None) -> tuple[list, list]:
    """Split *findings* into ``(known_findings, new_findings)`` by normalized membership.

    ``known`` of ``None`` means no suppression: everything is new.
    """
    if not known:
        return [], list(findings)
    known_findings = [finding for finding in findings if finding.normalized in known]
    new_findings = [finding for finding in findings if finding.normalized not in known]
    return known_findings, new_findings
