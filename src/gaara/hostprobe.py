"""Best-effort probe of the OpenCode host line (v2 ``@opencode/cli`` vs v1 ``opencode-ai``).

The host v2 honours ``permissions`` (shell/edit/subagent/read); the v1 line
(``opencode-ai``, major < 2) silently ignores them, so an agent ends up with
bash/edit/network enabled. ``install``/``doctor`` use this probe to warn, and
optionally fail closed (``--require-v2``).

The probe never raises: a missing binary, a timeout or any error resolves to the
``unknown`` line (docs/planning/2026-12-15-onboarding-e-enforcement-plan.md — D3).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from typing import NamedTuple

DEFAULT_BIN = "opencode"
ENV_BIN = "GAARA_OPENCODE_BIN"

# optional "v", then major.minor[.patch] where each part is digits or a wildcard "x" ("2.x.y").
_VERSION_RE = re.compile(r"(\d+)\.(\d+|[xX])(?:\.(\d+|[xX]))?")


class HostLine(NamedTuple):
    """Parsed host line: ``line`` is ``"v1"``/``"v2"``/``"unknown"``."""

    line: str
    version: str
    supported: bool


class HostProbe(NamedTuple):
    """A :class:`HostLine` plus the resolved binary path and the raw ``--version`` output."""

    line: str
    version: str
    supported: bool
    path: str
    raw: str


def parse_line(text: str | None) -> HostLine:
    """Map an ``opencode --version`` string to ``(line, version, supported)``.

    ``opencode v2.2.0``/``2.x.y`` → v2 (supported); ``1.19.6``/``opencode v1.x`` → v1;
    empty, ``None`` or garbage → unknown.
    """
    match = _VERSION_RE.search(text or "")
    if match is None:
        return HostLine("unknown", "", False)
    major = int(match.group(1))
    if major >= 2:
        return HostLine("v2", match.group(0), True)
    return HostLine("v1", match.group(0), False)


def probe(
    binary: str | None = None,
    *,
    which=shutil.which,
    run=subprocess.run,
) -> HostProbe:
    """Resolve and version-probe the host binary; never raises.

    ``which``/``run`` are injectable so tests do not need a real binary.
    """
    name = binary or os.environ.get(ENV_BIN, DEFAULT_BIN)
    try:
        resolved = which(name)
        if not resolved:
            return HostProbe("unknown", "", False, "", "")
        completed = run([resolved, "--version"], capture_output=True, text=True, timeout=2)
        raw = f"{completed.stdout or ''}{completed.stderr or ''}".strip()
    except Exception:  # noqa: BLE001 — best-effort probe: any failure = unknown
        return HostProbe("unknown", "", False, "", "")
    line, version, supported = parse_line(raw)
    return HostProbe(line, version, supported, resolved, raw)
