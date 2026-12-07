"""Transparent, weighted health score. No category score is hardcoded."""

from __future__ import annotations

from typing import Any

from .models import CategoryScore, Issue, SEVERITY_ORDER
from .utils import severity_counts

WEIGHTS: dict[str, int] = {
    "security": 24,
    "quality": 18,
    "documentation": 14,
    "testing": 14,
    "dependencies": 10,
    "structure": 8,
    "cicd": 7,
    "maintainability": 5,
}

LABELS = {
    "security": "Security",
    "quality": "Code Quality",
    "documentation": "Documentation",
    "testing": "Testing",
    "dependencies": "Dependencies",
    "structure": "Project Structure",
    "cicd": "CI/CD",
    "maintainability": "Maintainability",
}


def grade_for(score: int) -> tuple[str, str]:
    if score >= 90:
        return "A", "Excellent repository health"
    if score >= 80:
        return "B", "Healthy with minor issues"
    if score >= 70:
        return "C", "Needs attention in a few areas"
    if score >= 60:
        return "D", "At risk — fix the high-severity findings"
    return "F", "Critical — address security and testing gaps first"


def _category(key: str, score: int, summary: str, metrics: dict[str, Any]) -> CategoryScore:
    return CategoryScore(
        key=key,
        label=LABELS[key],
        score=max(0, min(100, int(round(score)))),
        weight=WEIGHTS[key],
        summary=summary,
        metrics=metrics,
    )


def compute_health(
    *,
    structure: dict[str, Any],
    security: dict[str, Any],
    quality: dict[str, Any],
    dependencies: dict[str, Any],
    documentation: dict[str, Any],
    testing: dict[str, Any],
    cicd: dict[str, Any],
    issues: list[Issue],
) -> dict[str, Any]:
    scores = {
        "security": security.get("score", 0),
        "quality": quality.get("score", 0),
        "documentation": documentation.get("score", 0),
        "testing": testing.get("score", 0),
        "dependencies": dependencies.get("score", 0),
        "structure": structure.get("score", 0),
        "cicd": cicd.get("score", 0),
        "maintainability": quality.get("maintainability_score", 0),
    }
    overall = int(round(sum(scores[key] * WEIGHTS[key] for key in WEIGHTS) / 100))
    grade, verdict = grade_for(overall)
    counts = severity_counts(issues)

    categories = [
        _category(
            "security", scores["security"], security.get("summary", ""),
            {
                "critical": security.get("counts", {}).get("critical", 0),
                "high": security.get("counts", {}).get("high", 0),
                "bandit": security.get("bandit", False),
            },
        ),
        _category(
            "quality", scores["quality"], quality.get("summary", ""),
            {
                "functions": quality.get("functions", 0),
                "unused_imports": quality.get("unused_imports", 0),
                "max_complexity": quality.get("max_complexity", 0),
            },
        ),
        _category(
            "documentation", scores["documentation"], documentation.get("summary", ""),
            {
                "readme": bool(documentation.get("readme_path")),
                "sections": documentation.get("sections", {}),
            },
        ),
        _category(
            "testing", scores["testing"], testing.get("summary", ""),
            {
                "test_files": testing.get("test_files", 0),
                "ratio": testing.get("ratio", 0),
                "frameworks": testing.get("frameworks", []),
            },
        ),
        _category(
            "dependencies", scores["dependencies"], dependencies.get("summary", ""),
            {
                "packages": dependencies.get("packages", 0),
                "vulnerabilities": dependencies.get("vulnerabilities", 0),
                "outdated": dependencies.get("outdated", 0),
                "offline": dependencies.get("offline", False),
            },
        ),
        _category(
            "structure", scores["structure"],
            f"{structure.get('files', 0)} files · "
            f"{', '.join(list(structure.get('languages', {}))[:3]) or 'no language detected'}",
            {
                "checks": structure.get("checks", {}),
                "source_files": structure.get("source_files", 0),
            },
        ),
        _category(
            "cicd", scores["cicd"], cicd.get("summary", ""),
            {
                "has_ci": cicd.get("has_ci", False),
                "runs_tests": cicd.get("runs_tests", False),
                "runs_security": cicd.get("runs_security", False),
                "dependabot": cicd.get("dependabot", False),
            },
        ),
        _category(
            "maintainability", scores["maintainability"],
            f"avg complexity {quality.get('avg_complexity', 0)} · "
            f"{quality.get('duplicated_lines', 0)} duplicated lines",
            {
                "avg_complexity": quality.get("avg_complexity", 0),
                "duplicated_lines": quality.get("duplicated_lines", 0),
                "large_functions": quality.get("large_functions", 0),
            },
        ),
    ]

    return {
        "overall": overall,
        "grade": grade,
        "verdict": verdict,
        "categories": categories,
        "counts": counts,
        "weights": WEIGHTS,
    }


def sort_issues(issues: list[Issue]) -> list[Issue]:
    return sorted(
        issues,
        key=lambda issue: (
            SEVERITY_ORDER.get(issue.severity, 5),
            issue.category,
            issue.file,
            issue.line or 0,
            issue.title,
        ),
    )
