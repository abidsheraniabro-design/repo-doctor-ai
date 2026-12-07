"""Run every analyzer against one workspace and assemble a ScanReport."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .code_quality_analyzer import analyze_quality
from .config import settings
from .database import new_scan_id
from .dependency_analyzer import analyze_dependencies
from .documentation_analyzer import analyze_documentation
from .health_score_engine import compute_health, sort_issues
from .models import ScanMetrics, ScanReport, jsonable
from .repository_manager import (RepoWorkspace, workspace_from_github,
                                 workspace_from_path, workspace_from_zip_bytes)
from .repository_scanner import analyze_structure, build_snapshot
from .sanitize import redact_text
from .security_analyzer import analyze_security
from .testing_analyzer import analyze_testing
from .cicd_analyzer import analyze_cicd
from .utils import dedupe_issues, make_issue


def _offline_default() -> bool:
    return os.environ.get("RD_OFFLINE", "").strip().lower() in {"1", "true", "yes", "on"}


def _safe(name: str, function: Callable[[], dict], errors: dict[str, str]) -> dict:
    try:
        return function()
    except Exception as exc:  # keep one analyzer from taking down a report
        errors[name] = exc.__class__.__name__
        return {
            "score": 50,
            "issues": [],
            "summary": f"{name.title()} analysis could not complete.",
        }


def scan_workspace(workspace: RepoWorkspace, offline: bool | None = None,
                   exclude: set[str] | None = None) -> ScanReport:
    started = time.monotonic()
    offline = _offline_default() if offline is None else offline
    workspace.info.description = redact_text(workspace.info.description)[:300]
    snapshot = build_snapshot(workspace.root, exclude=exclude)
    errors: dict[str, str] = {}

    structure = _safe("structure", lambda: analyze_structure(snapshot), errors)
    security = _safe("security", lambda: analyze_security(snapshot), errors)
    quality = _safe("quality", lambda: analyze_quality(snapshot), errors)
    dependencies = _safe(
        "dependencies", lambda: analyze_dependencies(snapshot, offline=offline), errors
    )
    documentation = _safe(
        "documentation", lambda: analyze_documentation(snapshot, workspace.info), errors
    )
    testing = _safe("testing", lambda: analyze_testing(snapshot), errors)
    cicd = _safe("cicd", lambda: analyze_cicd(snapshot), errors)

    issues = []
    for result in (structure, security, quality, dependencies, documentation, testing, cicd):
        issues.extend(result.get("issues", []))
    issues = dedupe_issues(issues)
    if errors:
        issues.append(make_issue(
            category="structure", severity="info", title="Some analyzers did not complete",
            description="The report is partial. Analyzers that failed: "
                        + ", ".join(sorted(errors)) + ".",
            remediation="Re-run the scan; if it persists, open an issue with the repository type.",
            confidence="confirmed", tags=["partial-report"],
            meta={"errors": errors},
        ))
    issues = sort_issues(issues)

    health = compute_health(
        structure=structure, security=security, quality=quality,
        dependencies=dependencies, documentation=documentation,
        testing=testing, cicd=cicd, issues=issues,
    )

    metrics = ScanMetrics(
        files_scanned=int(structure.get("files", len(snapshot.files))),
        source_files=snapshot.source_files,
        test_files=snapshot.test_files,
        total_lines=snapshot.total_lines,
        languages=dict(list(snapshot.languages.items())[:12]),
        frameworks=snapshot.frameworks[:10],
        key_files=snapshot.key_files,
        functions=int(quality.get("functions", 0)),
        duplicated_lines=int(quality.get("duplicated_lines", 0)),
        packages=int(dependencies.get("packages", 0)),
        vulnerabilities=int(dependencies.get("vulnerabilities", 0)),
        duration_ms=int((time.monotonic() - started) * 1000),
        offline=offline,
    )

    scan_id = new_scan_id()
    readme = documentation.get("readme_draft")
    report = ScanReport(
        id=scan_id,
        created_at=datetime.now(timezone.utc),
        repo=workspace.info,
        overall=health["overall"],
        grade=health["grade"],
        verdict=health["verdict"],
        categories=health["categories"],
        issues=issues,
        metrics=metrics,
        readme=jsonable(readme) if readme else {},
        analysis_flags={
            "errors": errors,
            "offline": offline,
            "bandit": bool(security.get("bandit")),
            "weights": health["weights"],
            "issue_counts": health["counts"],
        },
    )
    return report


def scan_github(url: str, branch: str = "", offline: bool | None = None) -> ScanReport:
    with workspace_from_github(url, branch) as workspace:
        return scan_workspace(workspace, offline=offline)


def scan_zip(data: bytes, filename: str = "upload.zip",
             offline: bool | None = None) -> ScanReport:
    with workspace_from_zip_bytes(data, filename) as workspace:
        return scan_workspace(workspace, offline=offline)


def scan_path(path: str | Path, source: str = "local",
              offline: bool | None = None,
              exclude: set[str] | None = None) -> ScanReport:
    with workspace_from_path(Path(path), source=source) as workspace:
        return scan_workspace(workspace, offline=offline, exclude=exclude)


def scan_self(offline: bool | None = None) -> ScanReport:
    # The intentionally vulnerable sample is a detector fixture, not product
    # source. It is excluded from the self-report but still scanned when a user
    # points the CLI or API at it directly.
    return scan_path(settings.repo_root, source="self", offline=offline,
                     exclude={"samples/vulnerable-demo"})


def report_to_dict(report: ScanReport) -> dict[str, Any]:
    return jsonable(report)
