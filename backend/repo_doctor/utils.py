"""Shared file walking, text reading, IDs and severity helpers."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from .config import settings
from .models import Issue, Severity
from .sanitize import BINARY_SUFFIXES, redact_evidence, redact_text

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "vendor", "dist", "build", ".next",
    ".nuxt", ".cache", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", "venv", "env", ".tox", "coverage", ".coverage", "target", "out",
    ".gradle", ".idea", ".vscode", "site-packages", "bower_components",
    ".terraform", ".serverless", "Pods", "DerivedData",
}

SOURCE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".kts",
    ".rb", ".php", ".cs", ".c", ".h", ".cc", ".cpp", ".hpp", ".swift", ".m",
    ".scala", ".sh", ".bash", ".zsh", ".lua", ".dart", ".ex", ".exs", ".clj",
    ".vue", ".svelte", ".astro",
}

CONFIG_EXTENSIONS = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".env", ".conf"}
TEXT_EXTENSIONS = SOURCE_EXTENSIONS | CONFIG_EXTENSIONS | {
    ".md", ".markdown", ".txt", ".rst", ".adoc", ".html", ".css", ".scss", ".sass",
    ".less", ".sql", ".xml", ".gradle", ".properties", ".lock", ".gitignore",
    ".dockerignore", ".editorconfig", ".gitattributes",
}

LANGUAGE_BY_EXT = {
    ".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".go": "Go", ".rs": "Rust", ".java": "Java",
    ".kt": "Kotlin", ".kts": "Kotlin", ".rb": "Ruby", ".php": "PHP", ".cs": "C#",
    ".c": "C", ".h": "C", ".cc": "C++", ".cpp": "C++", ".hpp": "C++",
    ".swift": "Swift", ".m": "Objective-C", ".scala": "Scala", ".sh": "Shell",
    ".bash": "Shell", ".zsh": "Shell", ".lua": "Lua", ".dart": "Dart",
    ".ex": "Elixir", ".exs": "Elixir", ".clj": "Clojure", ".vue": "Vue",
    ".svelte": "Svelte", ".astro": "Astro", ".html": "HTML", ".css": "CSS",
    ".scss": "SCSS", ".sql": "SQL",
}


ALLOWED_DOT_DIRS = {".github", ".devcontainer", ".circleci"}


def is_ignored(path: Path, root: Path) -> bool:
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    for index, part in enumerate(relative.parts):
        if part in IGNORED_DIRS:
            return True
        if part.startswith(".") and part not in ALLOWED_DOT_DIRS:
            # Allow dotfiles, but never descend into arbitrary hidden folders.
            if index < len(relative.parts) - 1:
                return True
    return False


def iter_files(root: Path, extensions: set[str] | None = None,
               exclude: set[str] | None = None):
    """Walk regular files with directory pruning; never follow symlinks.

    ``exclude`` contains repository-relative POSIX prefixes, used by the
    self-scan to omit intentionally vulnerable fixtures.
    """
    import os

    root = root.resolve()
    excluded = {item.strip("/") for item in (exclude or set()) if item.strip("/")}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(
            name for name in dirnames
            if name not in IGNORED_DIRS and not (
                name.startswith(".") and name not in ALLOWED_DOT_DIRS
            )
        )
        for filename in sorted(filenames):
            path = Path(dirpath) / filename
            if path.is_symlink() or not path.is_file():
                continue
            rel = relative(root, path)
            if any(rel == item or rel.startswith(item + "/") for item in excluded):
                continue
            if extensions is not None and path.suffix.lower() not in extensions:
                continue
            try:
                if path.stat().st_size > settings.max_file_bytes:
                    continue
            except OSError:
                continue
            yield path


def read_text(path: Path, max_bytes: int | None = None) -> str:
    limit = max_bytes or settings.max_file_bytes
    if path.suffix.lower() in BINARY_SUFFIXES:
        return ""
    try:
        size = path.stat().st_size
        if size == 0 or size > limit:
            return ""
        data = path.read_bytes()
    except OSError:
        return ""
    if b"\x00" in data[:2048]:
        return ""
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def count_lines(text: str) -> int:
    if not text:
        return 0
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def relative(root: Path, path: Path) -> str:
    try:
        return str(path.relative_to(root)).replace("\\", "/")
    except ValueError:
        return path.name


def slug(value: str, fallback: str = "item", max_length: int = 42) -> str:
    normalized = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", normalized).strip("-").lower()
    if not normalized:
        normalized = fallback
    return normalized[:max_length].strip("-") or fallback


def issue_id(category: str, title: str, file: str = "", line: int | None = None) -> str:
    parts = [category, slug(title), slug(file, "", 24)]
    if line:
        parts.append(str(line))
    return ":".join(part for part in parts if part)


def make_issue(
    *,
    category: str,
    severity: Severity,
    title: str,
    description: str,
    remediation: str = "",
    file: str = "",
    line: int | None = None,
    evidence: str = "",
    confidence: str = "confirmed",
    tags: list[str] | None = None,
    meta: dict | None = None,
    snippet: str = "",
) -> Issue:
    safe_evidence = redact_evidence(evidence)
    safe_snippet = redact_evidence(snippet, limit=1200)
    return Issue(
        id=issue_id(category, title, file, line),
        category=category,
        severity=severity,
        title=redact_text(title),
        description=redact_evidence(description, limit=500),
        remediation=remediation,
        file=file,
        line=line,
        evidence=safe_evidence,
        confidence=confidence,  # type: ignore[arg-type]
        tags=tags or [],
        meta=meta or {},
        snippet=safe_snippet,
    )


def severity_counts(issues: list[Issue]) -> dict[str, int]:
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for issue in issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    return counts


def dedupe_issues(issues: list[Issue]) -> list[Issue]:
    seen: set[str] = set()
    output: list[Issue] = []
    for issue in issues:
        key = issue.id
        if key in seen:
            continue
        seen.add(key)
        output.append(issue)
    return output


def line_number(text: str, needle: str, start: int = 0) -> int | None:
    index = text.find(needle, start)
    if index < 0:
        return None
    return text.count("\n", 0, index) + 1


def severity_penalty(severity: str) -> int:
    return {"critical": 30, "high": 18, "medium": 8, "low": 3, "info": 0}.get(severity, 0)
