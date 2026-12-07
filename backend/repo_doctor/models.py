"""Framework-free data models shared by every analyzer.

The production API adds Pydantic request schemas in ``schemas.py``. Keeping the
analysis core dependency-free means it also runs on constrained devices and in
the CLI without FastAPI installed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from datetime import datetime, timezone
from typing import Any, Literal

Severity = Literal["critical", "high", "medium", "low", "info"]
Confidence = Literal["confirmed", "potential"]

SEVERITY_ORDER: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def jsonable(value: Any) -> Any:
    """Recursively convert dataclasses/datetimes to JSON-safe values."""
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {key: jsonable(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


@dataclass
class RepoInfo:
    owner: str = ""
    name: str = "uploaded-repository"
    full_name: str = "uploaded-repository"
    url: str = ""
    branch: str = ""
    source: str = "upload"
    description: str = ""
    stars: int = 0
    license: str = ""
    default_branch: str = ""
    commit_sha: str = ""
    size_kb: int = 0


@dataclass
class Issue:
    id: str
    category: str
    severity: Severity
    title: str
    description: str
    remediation: str = ""
    file: str = ""
    line: int | None = None
    evidence: str = ""
    confidence: Confidence = "confirmed"
    tags: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    snippet: str = ""


@dataclass
class CategoryScore:
    key: str
    label: str
    score: int
    weight: int
    summary: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)


@dataclass
class ScanMetrics:
    files_scanned: int = 0
    source_files: int = 0
    test_files: int = 0
    total_lines: int = 0
    languages: dict[str, int] = field(default_factory=dict)
    frameworks: list[str] = field(default_factory=list)
    key_files: dict[str, bool] = field(default_factory=dict)
    functions: int = 0
    duplicated_lines: int = 0
    packages: int = 0
    vulnerabilities: int = 0
    duration_ms: int = 0
    offline: bool = False


@dataclass
class ScanReport:
    id: str
    created_at: datetime
    repo: RepoInfo
    overall: int
    grade: str
    verdict: str
    categories: list[CategoryScore]
    issues: list[Issue]
    metrics: ScanMetrics
    readme: dict[str, Any] = field(default_factory=dict)
    analysis_flags: dict[str, Any] = field(default_factory=dict)
    scanner_version: str = "1.0.0"
    score_version: str = "1.0.0"
    disclaimer: str = (
        "Static analysis can produce false positives. Treat findings as guidance, "
        "review every change, and distinguish confirmed vulnerabilities from potential issues."
    )


@dataclass
class AIFix:
    issue_id: str
    title: str
    explanation: str
    patch: str = ""
    language: str = "diff"
    risk: str = "medium"
    source: str = "static"


@dataclass
class AIFixResponse:
    scan_id: str
    provider: str
    model: str
    used_ai: bool
    consent: bool
    generated_at: datetime
    fixes: list[AIFix]
    notes: list[str] = field(default_factory=list)


@dataclass
class GitHubDraft:
    title: str
    body: str
    labels: list[str] = field(default_factory=list)
    patch: str = ""
    branch_suggestion: str = ""


@dataclass
class ReadmeDraft:
    markdown: str
    coverage: dict[str, bool]
    generated_by: str = "template"


@dataclass
class AnalysisBundle:
    """Everything an analyzer produces, combined by the orchestrator."""

    repo: RepoInfo
    structure: dict[str, Any]
    security: dict[str, Any]
    quality: dict[str, Any]
    dependencies: dict[str, Any]
    documentation: dict[str, Any]
    testing: dict[str, Any]
    cicd: dict[str, Any]
    issues: list[Issue] = field(default_factory=list)
    metrics: ScanMetrics = field(default_factory=ScanMetrics)
