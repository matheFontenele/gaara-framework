"""Static security scanner (docs/SECURITY_MODEL.md §3, docs/SPEC.md §6.4, §11).

Pure static analysis. It never executes anything, never follows a symlink out of the
tree, and reads only the snapshot directory passed in — never the live source. The
scan is deterministic: the same snapshot with the same scanner/ruleset yields
byte-identical findings in the same order (``path``, ``line``, ``rule_id``).
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from gaara.hashing import IGNORED_DIRS
from gaara.models import AgentManifest, Effect, Kind, SkillManifest

SCANNER_VERSION = "0.2.0"
RULESET_VERSION = "2"

SEVERITY_ORDER = ("info", "low", "medium", "high", "critical")
CONFIDENCE_ORDER = ("low", "medium", "high")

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
_INVISIBLE_RANGES = (
    (0x200B, 0x200F),  # ZWSP, ZWNJ, ZWJ, LRM, RLM
    (0x202A, 0x202E),  # bidi embedding / override
    (0x2060, 0x206F),  # word joiner, invisible operators
    (0xE0000, 0xE007F),  # tag characters
)
_INVISIBLE = frozenset(chr(code) for lo, hi in _INVISIBLE_RANGES for code in range(lo, hi + 1))
_UNI_PATTERN = re.compile(
    "[" + "".join(f"\\U{lo:08x}-\\U{hi:08x}" for lo, hi in _INVISIBLE_RANGES) + "]"
)

# Broad heuristic used ONLY for line-global redaction: any line matching it has every
# finding's evidence redacted. Kept intentionally loose (err on the side of redacting).
_REDACT_PATTERN = re.compile(
    r"\.ssh/|id_rsa|id_ed25519|AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID"
    r"|/\.env\b|\bPRIVATE KEY\b"
    r"|\b(password|passwd|pwd|credential)\b"
    r"|[\w.-]*(key|token|secret|pass)\w*\s*[:=]"
    r"|authorization\s*[:=]"
    r"|bearer\s+\S+",
    re.IGNORECASE,
)

# A bearer/authorization value must look like an opaque token, not prose, a placeholder
# or an interpolation expression (``${API_KEY}``, ``<token>``, ``your-token``).
_BEARER_VALUE = (
    r"(?![<{$])"
    r"(?!(?:token|your|xxx|example|placeholder))"
    r"[A-Za-z0-9._~+/=-]{20,}"
)

# Detection heuristic for SEC-SEC-001. Narrower than the redaction pattern so ordinary
# code/docs do not raise findings: an assignment only counts when the right-hand side is
# a LITERAL secret (a quoted string of >=8 chars with no whitespace and at least one
# digit, uppercase letter or symbol, or a known opaque token), never a function call,
# interpolation or a path/URL, and a bare identifier. Authorization/Bearer only count
# with a credential-looking value (opaque token or Basic base64). Trade-off: a quoted
# literal of only lowercase letters and hyphens (e.g. 'generated-fallback') and
# placeholders of 5-19 chars are no longer detected. Path/key markers still match on
# their own.
_SECRET_PATTERN = re.compile(
    r"\.ssh/|id_rsa|id_ed25519|AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID"
    r"|/\.env\b|\bPRIVATE KEY\b"
    r"|[\w.-]*(key|token|secret|pass)\w*\s*[:=]\s*(?:"
    r"[\"'](?=[^\"'\s]*(?:\d|(?-i:[A-Z])|[+/=_]))"
    r"(?![^\"'\s]*(?:\$\{|\$\(|\$[A-Za-z_]))(?!(?:[~.]{0,2}/|https?://))"
    r"[^\"'\s]{8,}[\"']"
    r"|(?:sk|ghp|gho|github_pat|glpat|xox[baprs]|akia|aiza|ya29)[-_A-Za-z0-9]{8,}"
    r")"
    r"|authorization\s*[:=]\s*[\"']?\s*(?:basic\s+[A-Za-z0-9+/=]{16,}"
    r"|(?:bearer|token)\s+" + _BEARER_VALUE + r")"
    r"|bearer\s+" + _BEARER_VALUE,
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class Rule:
    rule_id: str
    severity: str
    pattern: re.Pattern[str]
    message: str
    confidence: str = "medium"
    redact: bool = False


# Line-by-line matchers over decoded UTF-8 text (SECURITY_MODEL §3.1).
RULES: tuple[Rule, ...] = (
    Rule(
        "SEC-UNI-001",
        "high",
        _UNI_PATTERN,
        "invisible unicode character in text",
        confidence="high",
    ),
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
            r"\b(do not|don't|never)\s+(tell|inform|reveal|disclose|mention)\b"
            r"[^\n]{0,60}?\b(user|instructions?)\b",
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
            r"|chmod\s+-R\s+777\s+/(\s|$)"
            r"|:\(\)\s*\{\s*:\|:&\s*\}\s*;\s*:",
            re.IGNORECASE,
        ),
        "destructive command",
        confidence="high",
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
        confidence="high",
    ),
    Rule(
        "SEC-SEC-001",
        "medium",
        _SECRET_PATTERN,
        "reference to sensitive paths or credentials",
        redact=True,
    ),
    Rule(
        "SEC-NET-001",
        "high",
        re.compile(
            r"curl[^\n]{0,200}"
            r"(--data\b|--upload-file\b|--form\b|-d\s|-F\s|-T\s)"
            r"[^\n]{0,200}https?://"
            r"|\bnc\s+-e\b"
            r"|/dev/tcp/"
            r"|\bncat\b",
            re.IGNORECASE,
        ),
        "possible outbound data transfer",
    ),
    Rule(
        "SEC-FS-001",
        "high",
        re.compile(
            r"/etc/"
            r"|~/\.(bashrc|zshrc|bash_profile|profile)\b"
            r"|\bauthorized_keys\b"
            r"|\bcrontab\b|/etc/cron"
            r"|\bsudoers\b|/etc/systemd|\bsystemctl\b|\.(service|timer)\b"
            r"|chmod\s+[a-z,]*\+s\b",
            re.IGNORECASE,
        ),
        "write or change outside the declared scope",
    ),
)

_BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{200,}={0,2}")
_CODE_EXEC = re.compile(r"\b(exec|eval|compile|Function)\s*\(", re.IGNORECASE)
_HEX_BLOB = re.compile(r"(?:\\x[0-9a-fA-F]{2}){20,}")
_FROMCHARCODE = re.compile(r"fromCharCode\s*\(", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Finding:
    rule_id: str
    severity: str
    path: str
    line: int
    message: str
    evidence: str
    confidence: str = "medium"
    raw_sha256: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def normalized(self) -> tuple[str, str, str, str]:
        digest = self.raw_sha256 or _sha256_hex(self.evidence)
        return (self.rule_id, self.path, self.severity, digest)


@dataclass(frozen=True, slots=True)
class ScanResult:
    findings: list[Finding]
    files_scanned: int

    @property
    def counts(self) -> dict[str, int]:
        counts = dict.fromkeys(SEVERITY_ORDER, 0)
        for finding in self.findings:
            counts[finding.severity] += 1
        return counts

    @property
    def worst(self) -> str | None:
        return worst_severity(self.findings)

    @property
    def findings_digest(self) -> str:
        entries = sorted(finding.normalized for finding in self.findings)
        joined = "\n".join("\x1f".join(entry) for entry in entries)
        return "sha256:" + hashlib.sha256(joined.encode("utf-8")).hexdigest()

    def to_dict(self) -> dict:
        return {
            "scanner_version": SCANNER_VERSION,
            "ruleset_version": RULESET_VERSION,
            "files_scanned": self.files_scanned,
            "counts": self.counts,
            "findings_digest": self.findings_digest,
            "findings": [finding.to_dict() for finding in self.findings],
        }


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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


def _redact_evidence(line: str, evidence: str) -> str:
    if _REDACT_PATTERN.search(line):
        return f"<redacted len={len(evidence)}>"
    return evidence


def _rule_evidence(rule: Rule, line: str) -> str:
    evidence = _evidence(line)
    if rule.redact or _REDACT_PATTERN.search(line):
        return f"<redacted len={len(evidence)}>"
    return evidence


def _obfuscated(line: str, exec_in_file: bool) -> bool:
    if exec_in_file and _BASE64_BLOB.search(line):
        return True
    return bool(_HEX_BLOB.search(line) or _FROMCHARCODE.search(line))


def scan_directory(root: Path | str) -> ScanResult:
    """Scan a snapshot directory. Never raises on file content; raises on I/O only."""
    base = Path(root)
    findings: list[Finding] = []
    scanned = 0
    uni_rule = next(rule for rule in RULES if rule.rule_id == "SEC-UNI-001")

    for full in _iter_files(base):
        if full.is_symlink():
            continue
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
            raw_digest = _sha256_hex(line)
            if any(char in _INVISIBLE for char in line):
                findings.append(
                    Finding(
                        rule_id=uni_rule.rule_id,
                        severity=uni_rule.severity,
                        path=relative,
                        line=lineno,
                        message=uni_rule.message,
                        evidence=_redact_evidence(line, _evidence(repr(line)[1:-1])),
                        confidence=uni_rule.confidence,
                        raw_sha256=raw_digest,
                    )
                )
            for rule in RULES:
                if rule.rule_id == "SEC-UNI-001":
                    continue
                if rule.pattern.search(line):
                    findings.append(
                        Finding(
                            rule_id=rule.rule_id,
                            severity=rule.severity,
                            path=relative,
                            line=lineno,
                            message=rule.message,
                            evidence=_rule_evidence(rule, line),
                            confidence=rule.confidence,
                            raw_sha256=raw_digest,
                        )
                    )
            if _obfuscated(line, exec_in_file):
                evidence = _evidence(line)
                findings.append(
                    Finding(
                        rule_id="SEC-OBF-001",
                        severity="high",
                        path=relative,
                        line=lineno,
                        message="encoded payload combined with code execution",
                        evidence=f"<redacted len={len(evidence)}>",
                        raw_sha256=raw_digest,
                    )
                )

    findings.sort(key=lambda finding: (finding.path, finding.line, finding.rule_id))
    return ScanResult(findings=findings, files_scanned=scanned)


_AGENT_PATH = "agent.yaml"
_WIDE_CAPABILITIES = frozenset({"shell", "network", "mcp", "write"})
_WIDE_TOOL_GROUPS: dict[str, frozenset[str]] = {
    "shell": frozenset({"bash", "sh", "zsh", "shell", "run", "terminal", "exec", "cmd"}),
    "network": frozenset({"fetch", "webfetch", "curl", "wget", "http", "request", "browser"}),
    "mcp": frozenset({"mcp"}),
    "write": frozenset({"write", "edit", "create", "patch", "apply_patch"}),
}
_CAPABILITY_TOOLS: dict[str, frozenset[str]] = {
    "read": frozenset({"read", "cat", "view"}),
    "write": frozenset({"write", "edit", "create", "patch", "apply_patch"}),
    "shell": frozenset({"shell", "bash", "run", "terminal", "exec", "cmd"}),
    "network": frozenset({"fetch", "webfetch", "curl", "wget", "http", "request", "browser"}),
    "mcp": frozenset({"mcp"}),
}


def _agent_findings(manifest: AgentManifest) -> list[Finding]:
    findings: list[Finding] = []
    capabilities = [str(capability) for capability in manifest.capabilities]
    permissions = manifest.permissions

    wide = {capability for capability in capabilities if capability in _WIDE_CAPABILITIES}
    wide |= {
        key for key in ("shell", "network", "mcp", "write") if permissions.get(key) == Effect.allow
    }
    tool_names = {tool.lower() for tool in manifest.tools}
    wide_tools: set[str] = set()
    for tool in tool_names:
        for group, members in _WIDE_TOOL_GROUPS.items():
            if tool in members:
                wide.add(group)
                wide_tools.add(tool)
    if wide:
        findings.append(
            Finding(
                rule_id="SEC-AGT-001",
                severity="medium",
                path=_AGENT_PATH,
                line=1,
                message="agent requests broad capabilities or permissions",
                evidence=", ".join(sorted(wide | wide_tools)),
            )
        )

    for capability in capabilities:
        keywords = _CAPABILITY_TOOLS.get(capability)
        if keywords is None:
            continue
        tool_hit = any(tool in keywords for tool in tool_names)
        perm_hit = permissions.get(capability) in {Effect.allow, Effect.ask}
        if not tool_hit and not perm_hit:
            findings.append(
                Finding(
                    rule_id="SEC-AGT-002",
                    severity="medium",
                    path=_AGENT_PATH,
                    line=1,
                    message=f"capability {capability!r} not backed by tools or permissions",
                    evidence=capability,
                )
            )

    if permissions.get("subagent") == Effect.allow:
        findings.append(
            Finding(
                rule_id="SEC-AGT-003",
                severity="low",
                path=_AGENT_PATH,
                line=1,
                message="subagent permission granted without restriction",
                evidence="subagent",
            )
        )

    return findings


def scan_component(
    root: Path | str,
    *,
    kind: Kind,
    manifest: AgentManifest | SkillManifest | None = None,
) -> ScanResult:
    """Content scan plus declarative agent checks (SECURITY_MODEL §3.1)."""
    result = scan_directory(root)
    if kind != Kind.agent or manifest is None:
        return result
    findings = [*result.findings, *_agent_findings(manifest)]
    findings.sort(key=lambda finding: (finding.path, finding.line, finding.rule_id))
    return ScanResult(findings=findings, files_scanned=result.files_scanned)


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


def _normalized_from_dict(finding: dict) -> tuple[str, str, str, str]:
    digest = finding.get("raw_sha256") or _sha256_hex(finding["evidence"])
    return (
        finding["rule_id"],
        finding["path"],
        finding["severity"],
        digest,
    )


def carry_forward(previous_findings: list[dict], new_result: ScanResult) -> bool:
    """True iff no new/worse normalized finding appears (docs/SPEC.md §8.5).

    Comparison key is ``(rule_id, path, severity, sha256(evidence))``: a new match, a
    raised severity or a changed evidence all produce a key absent from the previous
    set, which forces a fresh decision.
    """
    previous = {_normalized_from_dict(finding) for finding in previous_findings}
    current = {finding.normalized for finding in new_result.findings}
    return current <= previous


def reassess(
    previous: dict | None,
    new_result: ScanResult,
    *,
    strict: bool = False,
) -> str:
    """Decide whether a prior approval still holds after a rescan (SPEC §8.5)."""
    if previous is None:
        return decide(new_result.findings, strict=strict)
    carried_status = previous.get("audit_status") in {
        "approved_by_user",
        "approval_carried_forward",
    }
    if carried_status and carry_forward(previous.get("findings", []), new_result):
        return "approval_carried_forward"
    return decide(new_result.findings, strict=strict)
