"""GitHub Action entry point.

Runs a scan without saving a shareable report, writes the requested artifact and
appends a short summary to the workflow step. Fails only when ``--fail-under`` is
set and the measured score is below it.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .models import jsonable
from .orchestrator import scan_path
from .report_generator import html_report, markdown_report


def _write_summary(report, output: str | None) -> None:
    target = Path(output or "repo-doctor-report.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    for issue in report.issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    lines = [
        f"## Repo Doctor AI: {report.overall}/100 (grade {report.grade})",
        "",
        f"**{report.repo.full_name}** — {report.verdict}",
        "",
        "| Category | Score | Weight |",
        "|---|---:|---:|",
    ]
    for category in report.categories:
        lines.append(f"| {category.label} | {category.score}/100 | {category.weight}% |")
    lines += [
        "",
        f"{len(report.issues)} findings: "
        f"{counts.get('critical', 0)} critical, {counts.get('high', 0)} high, "
        f"{counts.get('medium', 0)} medium, {counts.get('low', 0)} low.",
        "",
        "Static analysis can produce false positives. Secret values are redacted.",
    ]
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as handle:
            handle.write(f"score={report.overall}\n")
            handle.write(f"grade={report.grade}\n")
            handle.write(f"report-id={report.id}\n")
            handle.write(f"findings={len(report.issues)}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Repo Doctor AI in CI.")
    parser.add_argument("--target", default=".")
    parser.add_argument("--format", choices=("json", "markdown", "html"), default="markdown")
    parser.add_argument("--output", default="repo-doctor-report.md")
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--exclude", action="append", default=[],
                        help="Repository-relative path prefix to skip (repeatable).")
    parser.add_argument("--fail-under", type=int, default=0)
    args = parser.parse_args(argv)

    report = scan_path(Path(args.target), source="local", offline=args.offline,
                       exclude=set(args.exclude))
    payload = jsonable(report)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.format == "json":
        output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    elif args.format == "html":
        output.write_text(html_report(payload), encoding="utf-8")
    else:
        output.write_text(markdown_report(payload), encoding="utf-8")
    _write_summary(report, args.output)
    print(f"Repo Doctor AI: {report.overall}/100 (grade {report.grade}); "
          f"{len(report.issues)} findings; wrote {output}")
    if args.fail_under and report.overall < args.fail_under:
        print(f"::error::Health score {report.overall} is below --fail-under {args.fail_under}")
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
