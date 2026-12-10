#!/usr/bin/env python3
"""Scan a git repository's full history for high-signal secrets (stdlib only).

Built for the GAARA release audit (acceptance criterion 25). It walks every
commit, reads each historical blob once, and flags a small set of high-signal
credential patterns. It never prints secret material: each hit is reported as
``path:line:rule:<redacted len=N>``.

Exit status:
    0 - no high-signal secret outside the repository's known fixture paths
    1 - at least one unexpected high-signal match
    2 - usage or environment error (not a git repo, git missing, ...)

Known fixture paths carry synthetic credentials on purpose (the skill ships a
secrets scanner, so its own tests and DVWA-derived walkthroughs necessarily
include samples). A hit outside those paths fails the run.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Paths whose synthetic credentials are expected. A match anywhere else is
# reported as UNEXPECTED and makes the scan exit non-zero.
FIXTURE_PREFIXES: tuple[str, ...] = (
    "tests/",  # unit tests, corpus projects, expected reports
    "docs/baseline/",  # DVWA-derived historical baselines
    "docs/triage-notes.md",  # DVWA walkthrough with demo credentials
)

# Captured values that are obviously not live credentials.
PLACEHOLDERS: frozenset[str] = frozenset(
    {
        "changeme",
        "example",
        "false",
        "none",
        "null",
        "password",
        "redacted",
        "secret",
        "token",
        "true",
        "your-token-here",
        "your_token_here",
    }
)

# A captured "value" containing any of these is a code reference or template,
# not a literal secret (e.g. ``args.api_key``, ``os.environ["X"]``).
CODE_MARKERS: tuple[str, ...] = (".", "(", "[", "{", "$", "%", "<", "\u2026")

# AWS publishes this key verbatim as the documentation example.
CANONICAL_EXAMPLES: frozenset[str] = frozenset({"AKIAIOSFODNN7EXAMPLE"})


@dataclass(frozen=True)
class Rule:
    """A named regular expression for one class of credential."""

    name: str
    pattern: re.Pattern[str]


RULES: tuple[Rule, ...] = (
    Rule("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    Rule("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{22,}")),
    Rule("github-token", re.compile(r"\bghp_[A-Za-z0-9]{20,}")),
    Rule("openai-key", re.compile(r"\bsk-[A-Za-z0-9]{20,}")),
    Rule(
        "generic-credential",
        re.compile(
            r"(?i)(?:password|passwd|secret|token|api[_-]?key)"
            r"\s*=\s*[\"']?([^\s\"';]{8,})"
        ),
    ),
)

# A private key is only a finding when a plausible base64 body follows; a bare
# header (a docstring or a detection regex) is not a leak.
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP |ENCRYPTED )?PRIVATE KEY-----\r?\n"
    r"(?:[A-Za-z0-9+/=]{40,}\r?\n)+"
)

# (path, line, rule, redacted length)
Hit = tuple[str, int, str, int]


def _git(repo: Path, *args: str) -> bytes:
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git not found on PATH")
    result = subprocess.run(  # noqa: S603 - fixed argv, trusted local repo
        [git, "-C", str(repo), *args],
        capture_output=True,
        check=True,
    )
    return result.stdout


def _blob_paths(repo: Path) -> dict[str, set[str]]:
    """Map each historical blob sha to the set of paths it appeared under."""
    commits = _git(repo, "rev-list", "--all").decode().split()
    mapping: dict[str, set[str]] = {}
    for commit in commits:
        tree = _git(repo, "ls-tree", "-r", "-z", commit)
        for entry in tree.split(b"\0"):
            if not entry:
                continue
            meta, _, raw_path = entry.partition(b"\t")
            parts = meta.split(b" ")
            if len(parts) < 3 or parts[1] != b"blob":
                continue
            sha = parts[2].decode()
            mapping.setdefault(sha, set()).add(raw_path.decode("utf-8", "replace"))
    return mapping


def _read_blobs(repo: Path, shas: list[str]) -> dict[str, str]:
    """Read many blobs in one ``git cat-file --batch`` call."""
    if not shas:
        return {}
    git = shutil.which("git")
    if git is None:
        raise RuntimeError("git not found on PATH")
    result = subprocess.run(  # noqa: S603 - fixed argv, trusted local repo
        [git, "-C", str(repo), "cat-file", "--batch"],
        input="\n".join(shas).encode() + b"\n",
        capture_output=True,
        check=True,
    )
    data = result.stdout
    blobs: dict[str, str] = {}
    pos = 0
    for _ in shas:
        newline = data.index(b"\n", pos)
        header = data[pos:newline].split()
        pos = newline + 1
        if len(header) < 3 or header[1] != b"blob":
            continue  # missing object; nothing to scan
        size = int(header[2])
        blobs[header[0].decode()] = data[pos : pos + size].decode("utf-8", "replace")
        pos += size + 1  # payload plus its trailing newline
    return blobs


def _scan_text(text: str) -> list[tuple[int, str, int]]:
    hits: list[tuple[int, str, int]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule in RULES:
            for match in rule.pattern.finditer(line):
                value = match.group(1) if match.groups() else match.group(0)
                if value.lower() in PLACEHOLDERS:
                    continue
                if any(marker in value for marker in CODE_MARKERS):
                    continue
                if value in CANONICAL_EXAMPLES:
                    continue
                hits.append((lineno, rule.name, len(value)))
    for match in PRIVATE_KEY_RE.finditer(text):
        lineno = text.count("\n", 0, match.start()) + 1
        hits.append((lineno, "private-key", len(match.group(0))))
    return hits


def scan(repo: Path) -> tuple[list[Hit], int]:
    """Return every hit (deduplicated) and the number of blobs scanned."""
    mapping = _blob_paths(repo)
    blobs = _read_blobs(repo, list(mapping))
    findings: set[Hit] = set()
    for sha, paths in mapping.items():
        text = blobs.get(sha)
        if text is None:
            continue
        hits = _scan_text(text)
        for path in paths:
            for lineno, rule, length in hits:
                findings.add((path, lineno, rule, length))
    return sorted(findings), len(blobs)


def _is_fixture(path: str) -> bool:
    return any(path == prefix or path.startswith(prefix) for prefix in FIXTURE_PREFIXES)


def main(argv: list[str]) -> int:
    repo = Path(argv[1]) if len(argv) > 1 else Path.cwd()
    try:
        findings, blob_count = scan(repo)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    unexpected = 0
    for path, lineno, rule, length in findings:
        fixture = _is_fixture(path)
        if not fixture:
            unexpected += 1
        tag = "fixture" if fixture else "UNEXPECTED"
        print(f"{path}:{lineno}:{rule}:<redacted len={length}> [{tag}]")

    print(
        f"\nscanned {blob_count} blobs; {len(findings)} hits "
        f"({len(findings) - unexpected} fixture, {unexpected} unexpected)"
    )
    return 0 if unexpected == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
