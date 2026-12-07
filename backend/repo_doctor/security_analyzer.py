"""Secret, dangerous-pattern and optional Bandit security analysis.

Secrets are never rendered. Reports contain a fingerprint and a redacted label
only, so copying a report can never leak a credential.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tokenize
from pathlib import Path
from typing import Any

from .models import Issue
from .repository_scanner import FileInfo, Snapshot
from .sanitize import (GENERIC_ASSIGNMENT, SECRET_PATTERNS, fingerprint,
                       is_placeholder)
from .utils import make_issue, relative

SENSITIVE_NAMES = {
    ".env": "Environment file committed",
    "id_rsa": "Private SSH key committed",
    "id_dsa": "Private SSH key committed",
    "id_ed25519": "Private SSH key committed",
    "credentials.json": "Cloud credentials file committed",
    ".npmrc": "npm configuration committed",
    ".pypirc": "Python package credentials committed",
}

DANGEROUS_PATTERNS: list[tuple[str, set[str], re.Pattern[str], str, str, str]] = [
    ("python", {".py"}, re.compile(r"\beval\s*\("), "high",
     "Dynamic code execution with eval()",
     "Replace eval with explicit parsing (ast.literal_eval or a dispatcher)."),
    ("python", {".py"}, re.compile(r"\bexec\s*\("), "high",
     "Dynamic code execution with exec()",
     "Avoid exec; call named functions or use a safe template/DSL."),
    ("python", {".py"}, re.compile(r"subprocess\.[a-z_]+\([^)]*shell\s*=\s*True", re.S), "high",
     "Shell injection risk: subprocess(..., shell=True)",
     "Pass an argument list and keep shell=False."),
    ("python", {".py"}, re.compile(r"\bos\.system\s*\("), "high",
     "Shell injection risk: os.system()",
     "Use subprocess.run([...], check=True) with a fixed argument list."),
    ("python", {".py"}, re.compile(r"\bpickle\.loads?\s*\("), "high",
     "Unsafe deserialization with pickle",
     "Use JSON or another data-only format; never unpickle untrusted data."),
    ("python", {".py"}, re.compile(r"yaml\.load\s*\((?![^)]*Loader\s*=\s*yaml\.SafeLoader)", re.S),
     "medium", "yaml.load without SafeLoader",
     "Call yaml.safe_load() or pass Loader=yaml.SafeLoader."),
    ("python", {".py"}, re.compile(r"verify\s*=\s*False"), "medium",
     "TLS certificate verification disabled",
     "Remove verify=False and fix the certificate chain instead."),
    ("python", {".py"}, re.compile(r"except\s*:\s*(?:\n|$)"), "low",
     "Bare except hides failures",
     "Catch specific exceptions and log them with context."),
    ("javascript", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"\beval\s*\("), "high",
     "Dynamic code execution with eval()",
     "Avoid eval; parse data with JSON.parse or an explicit schema."),
    ("javascript", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"new\s+Function\s*\("), "high",
     "Dynamic code execution with new Function()",
     "Use a static function map instead of constructing code at runtime."),
    ("javascript", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"child_process\.exec\s*\("), "high",
     "Possible command injection via child_process.exec",
     "Use execFile/spawn with an argument array and validate input."),
    ("javascript", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"rejectUnauthorized\s*:\s*false"),
     "medium", "TLS certificate verification disabled",
     "Remove rejectUnauthorized:false and fix the certificate chain."),
    ("javascript", {".js", ".jsx", ".ts", ".tsx"}, re.compile(r"dangerouslySetInnerHTML"), "medium",
     "Raw HTML injection surface (dangerouslySetInnerHTML)",
     "Sanitize with a vetted HTML sanitizer or render text nodes."),
]

SKIP_SECRET_PATHS = {
    ".gitignore", ".dockerignore", ".env.example", ".env.sample", "env.example",
}


def _scan_secrets(snapshot: Snapshot) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[tuple[str, str, int]] = set()

    for info in snapshot.files:
        if info.path.lower().endswith(tuple(
            ext for ext in {".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".gz",
                            ".woff", ".woff2", ".ttf", ".mp4", ".mp3", ".ico"}
        )):
            continue
        text = snapshot.read(info)
        if not text or len(text) > 400_000:
            continue
        for kind, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(text):
                value = match.group(0)
                if is_placeholder(value):
                    continue
                line = text.count("\n", 0, match.start()) + 1
                key = (kind, info.path, line)
                if key in seen:
                    continue
                seen.add(key)
                issues.append(make_issue(
                    category="security",
                    severity="critical" if kind not in {"google-api-key"} else "high",
                    title=f"Possible {kind.replace('-', ' ')} committed",
                    description="A credential-shaped string was found in tracked source. "
                                "The value is redacted and is never written to this report.",
                    remediation="Revoke and rotate the credential immediately, remove it from git "
                                "history, and load it from an environment variable or secret store.",
                    file=info.path,
                    line=line,
                    evidence=f"Value withheld · sha256:{fingerprint(value)} · pattern:{kind}",
                    confidence="confirmed",
                    tags=["secret", kind],
                    meta={"kind": kind, "fingerprint": fingerprint(value)},
                ))

        if Path(info.path).name.lower() in SKIP_SECRET_PATHS:
            continue
        for match in GENERIC_ASSIGNMENT.finditer(text):
            value = match.group("value")
            if is_placeholder(value) or len(value) < 12:
                continue
            line = text.count("\n", 0, match.start()) + 1
            key = ("generic-credential", info.path, line)
            if key in seen:
                continue
            seen.add(key)
            test_fixture = bool(re.search(
                r"(^|/)(tests?|specs?|__tests__|fixtures)/|(^|/)test_", info.path.lower()
            ))
            issues.append(make_issue(
                category="security", severity="low" if test_fixture else "high",
                title="Hardcoded credential-like assignment",
                description="A literal secret, token or password appears to be assigned directly "
                            "in source. The value is redacted."
                            + (" This file looks like a test fixture; confirm whether the value "
                               "is a real credential before acting." if test_fixture else ""),
                remediation="Move the value into an environment variable or secret manager and "
                            "rotate it if it was ever pushed.",
                file=info.path, line=line,
                evidence=f"Value withheld · sha256:{fingerprint(value)}",
                confidence="potential", tags=["secret", "hardcoded-credential"],
                meta={"kind": "generic-credential", "fingerprint": fingerprint(value),
                      "test_fixture": test_fixture},
            ))
    return issues


def _scan_sensitive_files(snapshot: Snapshot) -> list[Issue]:
    issues: list[Issue] = []
    for info in snapshot.files:
        name = Path(info.path).name.lower()
        label = SENSITIVE_NAMES.get(name)
        if not label and name.endswith((".pem", ".p12", ".key")) and "public" not in name:
            label = "Key material committed"
        if not label and name.startswith(("service-account", "service_account")) and name.endswith(".json"):
            label = "Service account key committed"
        if not label or name in {".env.example", ".env.sample"}:
            continue
        if name == ".npmrc" and not re.search(r"(?i)(_authToken|token)\s*=", snapshot.read(info)):
            continue
        issues.append(make_issue(
            category="security",
            severity="high" if name != ".env" else "medium",
            title=label,
            description=f"`{info.path}` is tracked in the repository. Credential-bearing files "
                        "should not be committed even if this one currently looks empty.",
            remediation="Remove the file from git, add it to .gitignore, rotate any values it held, "
                        "and commit an .env.example instead.",
            file=info.path,
            evidence="File presence reported; contents not copied into this report.",
            confidence="potential" if name == ".env" else "confirmed",
            tags=["secret", "sensitive-file"],
            meta={"sensitive_file": name},
        ))
    return issues


def _literal_spans(text: str) -> list[tuple[int, int, int, int]]:
    """Return token spans for Python strings and comments.

    The security patterns are regular expressions. Without this filter, the
    analyzer would flag its own pattern table and documentation strings as
    executable code.
    """
    spans: list[tuple[int, int, int, int]] = []
    string_types = {tokenize.STRING, tokenize.COMMENT}
    fstring_middle = getattr(tokenize, "FSTRING_MIDDLE", None)
    if isinstance(fstring_middle, int):
        string_types.add(fstring_middle)
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type in string_types:
                (start_row, start_col), (end_row, end_col) = token.start, token.end
                spans.append((start_row, start_col, end_row, end_col))
    except (tokenize.TokenError, IndentationError):
        return spans
    return spans


def _in_literal(line: int, column: int, spans: list[tuple[int, int, int, int]]) -> bool:
    for start_row, start_col, end_row, end_col in spans:
        if start_row == end_row == line and start_col <= column < end_col:
            return True
        if start_row < line < end_row:
            return True
        if start_row == line and end_row > line and column >= start_col:
            return True
    return False


def _scan_patterns(snapshot: Snapshot) -> list[Issue]:
    issues: list[Issue] = []
    seen: set[tuple[str, int, str]] = set()
    skip_paths = re.compile(
        r"(^|/)(tests?|spec|__tests__|fixtures|examples?|samples?)/", re.I
    )

    for info in snapshot.sources():
        if skip_paths.search(info.path):
            continue
        text = snapshot.read(info)
        if not text:
            continue
        spans = _literal_spans(text) if info.language == "Python" else []
        for _language, extensions, pattern, severity, title, remediation in DANGEROUS_PATTERNS:
            if info.ext not in extensions:
                continue
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                column = match.start() - (text.rfind("\n", 0, match.start()) + 1)
                if spans and _in_literal(line, column, spans):
                    continue
                stripped = text.splitlines()[line - 1].strip() if line <= len(text.splitlines()) else ""
                if info.language != "Python" and stripped.startswith(("//", "/*", "*")):
                    continue
                key = (info.path, line, title)
                if key in seen:
                    continue
                seen.add(key)
                issues.append(make_issue(
                    category="security", severity=severity,  # type: ignore[arg-type]
                    title=title,
                    description="A coding pattern associated with injection, unsafe "
                                "deserialization or disabled transport security was detected.",
                    remediation=remediation,
                    file=info.path, line=line,
                    evidence=_line_snippet(text, line),
                    confidence="potential",
                    tags=["sast", "dangerous-pattern"],
                ))
    return issues


def _line_snippet(text: str, line: int, width: int = 160) -> str:
    lines = text.splitlines()
    if 0 < line <= len(lines):
        return re.sub(r"\s+", " ", lines[line - 1].strip())[:width]
    return ""


def _bandit(snapshot: Snapshot) -> list[Issue]:
    exe = shutil.which("bandit")
    if not exe:
        return []
    try:
        result = subprocess.run(
            [exe, "-r", str(snapshot.root), "-f", "json", "-q", "--exit-zero"],
            capture_output=True, text=True, timeout=45, check=False,
        )
        data = json.loads(result.stdout or "{}")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []

    issues: list[Issue] = []
    mapping = {"HIGH": "high", "MEDIUM": "medium", "LOW": "low"}
    for item in (data.get("results") or [])[:25]:
        filename = item.get("filename") or ""
        try:
            rel = relative(snapshot.root, Path(filename))
        except Exception:
            rel = Path(filename).name
        severity = mapping.get(str(item.get("issue_severity", "")).upper(), "low")
        issues.append(make_issue(
            category="security", severity=severity,  # type: ignore[arg-type]
            title=f"Bandit: {item.get('test_name') or item.get('test_id') or 'finding'}",
            description=(item.get("issue_text") or "Bandit reported a potential security issue.")[:400],
            remediation="Review the Bandit rule documentation and validate the finding manually.",
            file=rel, line=item.get("line_number"),
            evidence=_line_snippet(snapshot.read(rel), int(item.get("line_number") or 0)),
            confidence="potential", tags=["bandit", str(item.get("test_id") or "")]
        ))
    return issues


def analyze_security(snapshot: Snapshot) -> dict[str, Any]:
    issues = _scan_secrets(snapshot)
    issues += _scan_sensitive_files(snapshot)
    issues += _scan_patterns(snapshot)
    issues += _bandit(snapshot)

    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for issue in issues:
        if issue.severity in counts:
            counts[issue.severity] += 1
    score = max(0, 100 - counts["critical"] * 32 - counts["high"] * 18
                - counts["medium"] * 7 - counts["low"] * 2)

    return {
        "score": score,
        "issues": issues,
        "counts": counts,
        "secrets": counts["critical"] + counts["high"],
        "bandit": bool(shutil.which("bandit")),
        "summary": (
            f"{counts['critical']} critical and {counts['high']} high-severity security findings."
            if issues else "No secret or dangerous-pattern findings in scanned files."
        ),
    }
