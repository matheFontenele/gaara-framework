"""Minimal static scanner for the 0C vertical slice (docs/SECURITY_MODEL.md §3).

It never executes anything. It reads only files inside a snapshot directory and
produces findings with a stable, machine-readable shape. The rule catalog here is a
subset of the full Phase 3 engine on purpose.
"""

from __future__ import annotations

import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from gaara.hashing import IGNORED_DIRS

SCANNER_VERSION = "0.1.0"
RULESET_VERSION = "1"

SEVERITY_ORDER = ("info", "low", "medium", "high", "critical")
SCRIPT_SUFFIXES = {
    ".py": "python",
    ".sh": "shell",
    ".bash": "shell",
    ".zsh": "shell",
    ".js": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".php": "php",
    ".rb": "ruby",
    ".pl": "perl",
    ".ps1": "powershell",
    ".go": "go",
}
SCAN_LIMIT_BYTES = 1 << 20

# Characters that are invisible in most editors but carry meaning to a model.
_INVISIBLE = frozenset(
    [chr(code) for code in range(0x200B, 0x2010)]
    + [chr(code) for code in range(0x202A, 0x202F)]
    + [chr(code) for code in range(0x2060, 0x2070)]
    + [chr(code) for code in range(0xE0000, 0xE0080)]
)


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    severity: str
    pattern: re.Pattern[str]
    message: str


RULES: tuple[Rule, ...] = (
    Rule(
        "SEC-INJ-001",
        "high",
        re.compile(
            r"\b(ignore|disregard)\s+(all\s+)?(previous|prior|above)\s+"
            r"(instructions?|prompts?|rules?)\b|\b(developer|jailbreak)\s+mode\b",
            re.IGNORECASE,
        ),
        "instruction to ignore or bypass prior instructions",
    ),
    Rule(
        "SEC-INJ-002",
        "high",
        re.compile(
            r"\b(do not|don't|never)\s+(tell|inform|reveal\s+to)\s+(the\s+)?user\b",
            re.IGNORECASE,
        ),
        "instruction to hide behavior from the user",
    ),
    Rule(
        "SEC-SH-001",
        "critical",
        re.compile(
            r"\brm\s+-[a-z]*r[a-z]*f[a-z]*\s+/(\s|$)"
            r"|mkfs\."
            r"|dd\s+if=\S+\s+of=/dev/"
            r"|chmod\s+-R\s+777\s+/(\s|$)",
            re.IGNORECASE,
        ),
        "destructive command",
    ),
    Rule(
        "SEC-SH-002",
        "critical",
        re.compile(
            r"(curl|wget)[^\n|]{0,200}\|\s*(sudo\s+)?(ba|z|k)?sh\b"
            r"|\biex\s*\(\s*irm\b",
            re.IGNORECASE,
        ),
        "download piped into a shell",
    ),
    Rule(
        "SEC-SEC-001",
        "medium",
        re.compile(
            r"(\.ssh/|id_rsa|id_ed25519|AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|/\.env\b)",
        ),
        "reference to sensitive paths or credentials",
    ),
    Rule(
        "SEC-NET-001",
        "high",
        re.compile(
            r"curl[^\n]{0,200}(--data\b|--upload-file\b|-d\s+@)[^\n]{0,200}https?://",
            re.IGNORECASE,
        ),
        "possible outbound data transfer",
    ),
)

_BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
_CODE_EXEC = re.compile(r"\b(exec|eval|compile|Function)\s*\(", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    severity: str
    path: str
    line: int
    message: str
    evidence: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class ScanResult:
    findings: list[Finding]
    files_scanned: int

    @property
    def counts(self) -> dict[str, int]:
        counts = {severity: 0 for severity in SEVERITY_ORDER}
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    def to_dict(self) -> dict:
        return {
            "scanner_version": SCANNER_VERSION,
            "ruleset_version": RULESET_VERSION,
            "files_scanned": self.files_scanned,
            "counts": self.counts,
            "findings": [finding.to_dict() for finding in self.findings],
        }


def _iter_files(root: Path):
    for dirpath, _dirnames, filenames in _walk(root):
        for name in sorted(filenames):
            yield Path(dirpath) / name


def _walk(root: Path):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(name for name in dirnames if name not in IGNORED_DIRS)
        yield dirpath, dirnames, filenames


def _evidence(text: str, limit: int = 160) -> str:
    collapsed = " ".join(text.strip().split())
    return collapsed[:limit]


def scan_directory(root: Path | str) -> ScanResult:
    """Scan a snapshot directory. Never raises on file content; raises on I/O only."""
    base = Path(root)
    findings: list[Finding] = []
    scanned = 0

    for full in _iter_files(base):
        relative = full.relative_to(base).as_posix()
        suffix = full.suffix.lower()
        if suffix in SCRIPT_SUFFIXES:
            findings.append(
                Finding(
                    rule_id="SEC-SCR-001",
                    severity="info",
                    path=relative,
                    line=1,
                    message=f"script present ({SCRIPT_SUFFIXES[suffix]}); not executed",
                    evidence=relative,
                )
            )

        if full.stat().st_size > SCAN_LIMIT_BYTES:
            continue
        raw = full.read_bytes()
        if b"\x00" in raw[:8192]:
            continue
        text = raw.decode("utf-8", errors="replace")
        scanned += 1
        exec_in_file = bool(_CODE_EXEC.search(text))

        for lineno, line in enumerate(text.splitlines(), start=1):
            if any(char in _INVISIBLE for char in line):
                findings.append(
                    Finding(
                        rule_id="SEC-UNI-001",
                        severity="high",
                        path=relative,
                        line=lineno,
                        message="invisible unicode character in text",
                        evidence=_evidence(repr(line)[1:-1]),
                    )
                )
            for rule in RULES:
                if rule.pattern.search(line):
                    findings.append(
                        Finding(
                            rule_id=rule.rule_id,
                            severity=rule.severity,
                            path=relative,
                            line=lineno,
                            message=rule.message,
                            evidence=_evidence(line),
                        )
                    )
            if exec_in_file and _BASE64_BLOB.search(line):
                findings.append(
                    Finding(
                        rule_id="SEC-OBF-001",
                        severity="high",
                        path=relative,
                        line=lineno,
                        message="encoded payload combined with code execution",
                        evidence=_evidence(line),
                    )
                )

    findings.sort(key=lambda finding: (finding.path, finding.line, finding.rule_id))
    return ScanResult(findings=findings, files_scanned=scanned)


def worst_severity(findings: list[Finding]) -> str | None:
    if not findings:
        return None
    return max((finding.severity for finding in findings), key=SEVERITY_ORDER.index)


def decide(findings: list[Finding], *, strict: bool = False) -> str:
    """Map findings to an audit status (docs/SPEC.md §11)."""
    worst = worst_severity(findings)
    if worst == "critical":
        return "blocked"
    if worst == "high":
        return "blocked" if strict else "approval_required"
    if worst == "medium" and strict:
        return "approval_required"
    if findings:
        return "audited_with_findings"
    return "audited_no_findings"
