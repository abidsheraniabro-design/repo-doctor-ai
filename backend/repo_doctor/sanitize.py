"""Secret detection patterns plus redaction helpers.

Everything that leaves an analyzer goes through :func:`redact_text` and
:func:`redact_evidence`. Raw secret values are never stored or rendered.
"""

from __future__ import annotations

import hashlib
import re

REDACTED = "[REDACTED]"

# Ordered most specific first. These never leave the process.
SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,255}\b")),
    ("github-fine-grained", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,255}\b")),
    ("google-api-key", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,80}\b")),
    ("stripe-live-key", re.compile(r"\bsk_live_[0-9A-Za-z]{20,80}\b")),
    ("openai-key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,120}\b")),
    ("anthropic-key", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{30,120}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b")),
    ("npm-token", re.compile(r"\bnpm_[A-Za-z0-9]{30,80}\b")),
    ("databricks-token", re.compile(r"\bdapi[0-9a-f]{32}\b")),
]

# Generic assignments are only reported when they look like a literal value,
# not an environment lookup or a documented placeholder.
GENERIC_ASSIGNMENT = re.compile(
    r"""(?ix)
    (?:api[_-]?key|apikey|secret(?:[_-]?key)?|access[_-]?token|auth[_-]?token|
       password|passwd|client[_-]?secret|private[_-]?key)
    \s*[:=]\s*
    (?P<quote>["'])
    (?P<value>[^"'\n]{12,200})
    (?P=quote)
    """
)

PLACEHOLDER = re.compile(
    r"""(?ix)
    (?:example|sample|dummy|fake|test|placeholder|changeme|change_me|your[_-]?|
       replace[_-]?me|xxx+|\*{3,}|<[^>]+>|\$\{[^}]+\}|process\.env|os\.environ|
       getenv|redacted|not[_-]?a[_-]?real)
    """
)

BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".gz",
    ".tar", ".tgz", ".whl", ".jar", ".mp3", ".mp4", ".mov", ".woff", ".woff2",
    ".ttf", ".otf", ".eot", ".so", ".dylib", ".dll", ".exe", ".bin", ".class",
    ".pyc", ".sqlite", ".db",
}


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:10]


def is_placeholder(value: str) -> bool:
    return bool(PLACEHOLDER.search(value or ""))


def redacted_label(kind: str, value: str = "") -> str:
    suffix = f" sha256:{fingerprint(value)}" if value else ""
    return f"[REDACTED:{kind}{suffix}]"


def redact_text(text: str) -> str:
    """Replace every known secret pattern in arbitrary text."""
    if not text:
        return ""
    result = text
    for kind, pattern in SECRET_PATTERNS:
        result = pattern.sub(redacted_label(kind), result)
    return result


def redact_evidence(text: str, limit: int = 320) -> str:
    """Sanitize a code snippet or log line before it is stored in a report."""
    if not text:
        return ""
    result = redact_text(text)
    result = GENERIC_ASSIGNMENT.sub(
        lambda match: match.group(0).replace(match.group("value"), REDACTED),
        result,
    )
    result = result.replace("\x00", "")
    result = "\n".join(line.rstrip() for line in result.splitlines())
    if len(result) > limit:
        result = result[:limit].rstrip() + "…"
    return result


def contains_secret_pattern(text: str) -> bool:
    return any(pattern.search(text or "") for _, pattern in SECRET_PATTERNS)
