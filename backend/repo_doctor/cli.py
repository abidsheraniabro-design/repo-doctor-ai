"""Command-line interface for Repo Doctor AI.

Examples:
    repo-doctor scan ./path --format markdown --output report.md
    repo-doctor scan https://github.com/owner/repo --branch main --offline
    repo-doctor badge <scan-id> --output badge.svg
    repo-doctor serve --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import settings
from .database import cleanup_expired, get_scan, save_scan
from .models import jsonable
from .orchestrator import scan_github, scan_path, scan_zip
from .report_generator import badge_svg, html_report, markdown_report
from .repository_manager import RepositoryError
from .security_analyzer import analyze_security  # noqa: F401  (public API compatibility)


def _emit(text: str, output: str | None) -> None:
    if output:
        Path(output).write_text(text, encoding="utf-8")
        print(f"wrote {output}")
    else:
        print(text)


def _summary(report) -> str:
    counts = {}
    for issue in report.issues:
        counts[issue.severity] = counts.get(issue.severity, 0) + 1
    lines = [
        f"{report.repo.full_name}",
        f"Health: {report.overall}/100 (grade {report.grade}) — {report.verdict}",
        f"Files: {report.metrics.files_scanned} · source: {report.metrics.source_files} · "
        f"tests: {report.metrics.test_files} · findings: {len(report.issues)}",
        f"Critical {counts.get('critical', 0)} · high {counts.get('high', 0)} · "
        f"medium {counts.get('medium', 0)} · low {counts.get('low', 0)} · info {counts.get('info', 0)}",
        "",
        "Categories:",
    ]
    for category in report.categories:
        lines.append(f"  {category.label:<20} {category.score:>3}/100  ({category.weight}%)  {category.summary}")
    if report.issues:
        lines += ["", "Priority findings:"]
        for issue in report.issues[:8]:
            location = f" — {issue.file}" + (f":{issue.line}" if issue.line else "")
            lines.append(f"  [{issue.severity.upper():8}] {issue.title}{location}")
        if len(report.issues) > 8:
            lines.append(f"  … and {len(report.issues) - 8} more")
    lines += [
        "",
        "This is static analysis. Verify findings before acting; secret values are redacted.",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="repo-doctor",
        description="Scan a GitHub repository or local folder for real health issues.",
    )
    parser.add_argument("--version", action="version", version=f"repo-doctor {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    scan = subparsers.add_parser("scan", help="Scan a repository URL or local folder")
    scan.add_argument("target", help="GitHub URL, local folder, or .zip archive")
    scan.add_argument("--branch", default="", help="GitHub branch to analyze")
    scan.add_argument("--offline", action="store_true", help="Skip PyPI/npm/OSV network lookups")
    scan.add_argument("--no-save", action="store_true", help="Do not store a shareable report")
    scan.add_argument("--format", choices=("summary", "json", "markdown", "html"), default="summary")
    scan.add_argument("--output", help="Write output to a file instead of stdout")

    report = subparsers.add_parser("report", help="Print a stored report")
    report.add_argument("scan_id")
    report.add_argument("--format", choices=("json", "markdown", "html"), default="json")
    report.add_argument("--output")

    badge = subparsers.add_parser("badge", help="Render the SVG badge for a stored report")
    badge.add_argument("scan_id")
    badge.add_argument("--output", default="badge.svg")

    subparsers.add_parser("cleanup", help="Delete expired stored reports")

    serve = subparsers.add_parser("serve", help="Run the FastAPI server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    return parser


def _execute_scan(args: argparse.Namespace):
    target = args.target
    lower = target.lower()
    if lower.startswith(("http://", "https://")) or lower.startswith("github.com/"):
        return scan_github(target, branch=args.branch, offline=args.offline)
    path = Path(target).expanduser()
    if not path.exists():
        raise RepositoryError(f"Path not found: {target}")
    if path.is_file() and path.suffix.lower() == ".zip":
        return scan_zip(path.read_bytes(), path.name, offline=args.offline)
    return scan_path(path, offline=args.offline)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0

    try:
        if args.command == "cleanup":
            print(f"deleted {cleanup_expired()} expired report(s)")
            return 0

        if args.command == "serve":
            import uvicorn

            uvicorn.run("repo_doctor.main:app", host=args.host, port=args.port,
                        reload=args.reload)
            return 0

        if args.command == "report":
            stored = get_scan(args.scan_id)
            if not stored:
                print("report not found or expired", file=sys.stderr)
                return 1
            if args.format == "json":
                _emit(json.dumps(stored, indent=2, ensure_ascii=False), args.output)
            elif args.format == "markdown":
                _emit(markdown_report(stored), args.output)
            else:
                _emit(html_report(stored), args.output)
            return 0

        if args.command == "badge":
            stored = get_scan(args.scan_id)
            if not stored:
                print("report not found or expired", file=sys.stderr)
                return 1
            _emit(badge_svg(int(stored.get("overall", 0))), args.output)
            return 0

        report = _execute_scan(args)
        payload = jsonable(report)
        if not args.no_save:
            try:
                save_scan(payload)
            except Exception as exc:  # a report is still useful without persistence
                print(f"warning: could not store report ({exc.__class__.__name__})",
                      file=sys.stderr)
        if args.format == "json":
            _emit(json.dumps(payload, indent=2, ensure_ascii=False), args.output)
        elif args.format == "markdown":
            _emit(markdown_report(payload), args.output)
        elif args.format == "html":
            _emit(html_report(payload), args.output)
        else:
            _emit(_summary(report), args.output)
            if not args.no_save:
                print(f"\nreport id: {report.id}")
        return 0
    except RepositoryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        print(f"error: {exc.__class__.__name__}: safe failure; rerun with debug logging",
              file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
