"""Time helpers shared by state-writing modules."""

from __future__ import annotations

from datetime import UTC, datetime


def utcnow() -> str:
    """RFC 3339 UTC timestamp with a ``Z`` suffix (no microseconds)."""
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
