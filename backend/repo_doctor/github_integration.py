"""Optional GitHub integration: drafts by default, writes only on confirmation.

No code is ever pushed. Issue creation requires ``RD_GITHUB_WRITE`` to be on, a
server-side token and an explicit ``confirm=true`` from the caller. Pull requests
are returned as reviewable drafts and patches.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from .config import settings
from .models import GitHubDraft
from .repository_manager import RepositoryError, parse_github_url
from .sanitize import redact_text


def _headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": settings.user_agent,
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def github_status() -> dict[str, Any]:
    return {
        "token_configured": bool(settings.github_token),
        "write_enabled": bool(settings.github_write_enabled),
        "drafts_available": True,
        "message": (
            "Issue creation is enabled for confirmed requests."
            if settings.github_write_enabled
            else "Drafts only. Set GITHUB_TOKEN and RD_GITHUB_WRITE=true to enable issue creation."
        ),
    }


def _repo_parts(report: dict[str, Any]) -> tuple[str, str]:
    repo = report.get("repo") or {}
    owner = str(repo.get("owner") or "")
    name = str(repo.get("name") or "")
    if owner and name:
        return owner, name
    full = str(repo.get("full_name") or "")
    if "/" in full:
        try:
            return parse_github_url(f"https://github.com/{full}")
        except RepositoryError:
            pass
    url = str(repo.get("url") or "")
    if url:
        try:
            return parse_github_url(url)
        except RepositoryError:
            pass
    raise RepositoryError("This report is not linked to a public GitHub repository.")


def _location(issue: dict[str, Any]) -> str:
    path = str(issue.get("file") or "").strip()
    if not path:
        return ""
    line = issue.get("line")
    return f"`{path}" + (f":{line}" if line else "") + "`"


def _score_table(report: dict[str, Any]) -> str:
    rows = ["| Category | Score | Weight |", "|---|---:|---:|"]
    for category in report.get("categories") or []:
        rows.append(
            f"| {category.get('label', '')} | {category.get('score', 0)}/100 | "
            f"{category.get('weight', 0)}% |"
        )
    return "\n".join(rows)


def _top_issues(report: dict[str, Any], limit: int = 12) -> list[dict[str, Any]]:
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    issues = [issue for issue in report.get("issues") or [] if issue.get("severity") != "info"]
    return sorted(issues, key=lambda issue: order.get(str(issue.get("severity")), 9))[:limit]


def issue_draft(report: dict[str, Any], origin: str = "") -> GitHubDraft:
    owner, name = _repo_parts(report)
    repo = report.get("repo") or {}
    counts = (report.get("analysis_flags") or {}).get("issue_counts")
    if not isinstance(counts, dict):
        counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
        for issue in report.get("issues") or []:
            severity = str(issue.get("severity") or "info")
            counts[severity] = counts.get(severity, 0) + 1
    top = _top_issues(report)
    lines = [
        f"## Repo Doctor AI report: {report.get('overall', 0)}/100 (grade {report.get('grade', '?')})",
        "",
        f"Automated static analysis of `{owner}/{name}`"
        + (f" (`{repo.get('branch')}`)" if repo.get("branch") else "")
        + f" found **{len(report.get('issues') or [])} findings**: "
        f"{counts.get('critical', 0)} critical, {counts.get('high', 0)} high, "
        f"{counts.get('medium', 0)} medium and {counts.get('low', 0)} low.",
        "",
        f"> {report.get('verdict') or ''}",
        "",
        "### Category scores",
        "",
        _score_table(report),
        "",
        "### Highest-priority findings",
        "",
    ]
    if not top:
        lines.append("No high-severity findings were detected. Review low-priority items in the full report.")
    for issue in top:
        location = _location(issue)
        lines.append(
            f"- **[{str(issue.get('severity', 'info')).title()}] {issue.get('title', '')}**"
            + (f" — {location}" if location else "")
        )
        description = redact_text(str(issue.get("description") or ""))
        if description:
            lines.append(f"  {description}")
        remediation = redact_text(str(issue.get("remediation") or ""))
        if remediation:
            lines.append(f"  _Suggested fix:_ {remediation}")

    lines += [
        "",
        "### How to reproduce",
        "",
        "Run Repo Doctor AI against this repository and review the report. "
        "Nothing was executed during analysis and secret values are redacted.",
        "",
    ]
    if report.get("id"):
        lines.append(
            f"- Report: {origin.rstrip('/') + '/report/' + str(report['id']) if origin else 'local report'}"
        )
    lines += [
        f"- Source: {repo.get('url') or 'uploaded archive'}",
        "",
        "---",
        "_Generated by Repo Doctor AI. Static analysis can produce false positives; "
        "verify each finding before changing code or rotating credentials._",
    ]
    labels = ["repo-doctor"]
    present = {str(issue.get("category") or "") for issue in top}
    for category, label in (
        ("security", "security"), ("dependencies", "dependencies"),
        ("testing", "testing"), ("documentation", "documentation"),
        ("cicd", "ci"), ("quality", "code-quality"), ("maintainability", "code-quality"),
    ):
        if category in present and label not in labels:
            labels.append(label)
    return GitHubDraft(
        title=f"Repo Doctor: {len(top)} priority finding(s) — health {report.get('overall', 0)}/100",
        body="\n".join(lines).strip() + "\n",
        labels=labels[:6],
        branch_suggestion=f"repo-doctor/fixes-{datetime.now(timezone.utc).strftime('%Y%m%d')}",
    )


def pr_draft(report: dict[str, Any], fixes: list[dict[str, Any]], origin: str = "") -> GitHubDraft:
    owner, name = _repo_parts(report)
    draft = issue_draft(report, origin)
    patch_chunks = [
        str(fix.get("patch") or "").rstrip()
        for fix in fixes
        if str(fix.get("patch") or "").lstrip().startswith(("diff --git", "---"))
    ]
    patch = "\n\n".join(chunk for chunk in patch_chunks if chunk)
    if patch:
        patch += "\n"
    body = [
        "## Summary",
        "",
        f"This draft proposes fixes for `{owner}/{name}` based on Repo Doctor AI scan "
        f"`{report.get('id', '')}` (health {report.get('overall', 0)}/100).",
        "",
        "Every patch below was generated from static rules or an explicitly consented AI "
        "provider. **Review and test before applying.** No files were modified and no code "
        "was executed by Repo Doctor AI.",
        "",
        "### Included suggestions",
        "",
    ]
    for fix in fixes[:12]:
        body.append(f"- **{fix.get('title', 'Suggestion')}** — risk: {fix.get('risk', 'medium')}")
    body += [
        "",
        "### Apply locally",
        "",
        "```sh",
        "git switch -c repo-doctor/fixes",
        "git apply repo-doctor.patch",
        "# run the project test suite",
        "```",
        "",
        "Generate `repo-doctor.patch` from the fixes panel, or copy the relevant hunks manually.",
        "",
        "---",
        "_Draft only. Repo Doctor never pushes commits or opens pull requests automatically._",
    ]
    return GitHubDraft(
        title=f"Draft fixes: Repo Doctor AI findings for {name}",
        body="\n".join(body),
        labels=[label for label in draft.labels if label != "repo-doctor"][:4],
        patch=patch,
        branch_suggestion=draft.branch_suggestion,
    )


def create_issue(report: dict[str, Any], confirm: bool, origin: str = "") -> dict[str, Any]:
    # Validate the report is linked to a GitHub repo first: a report that cannot
    # be posted anywhere is a client error (400), regardless of server write config.
    owner, name = _repo_parts(report)
    if not confirm:
        raise PermissionError("Creating a GitHub issue requires confirm=true.")
    if not settings.github_write_enabled:
        raise PermissionError(
            "GitHub writes are disabled. Set GITHUB_TOKEN and RD_GITHUB_WRITE=true on the server."
        )
    draft = issue_draft(report, origin)
    url = f"https://api.github.com/repos/{owner}/{name}/issues"
    try:
        with httpx.Client(timeout=settings.http_timeout, headers=_headers()) as client:
            response = client.post(url, json={
                "title": draft.title,
                "body": draft.body,
                "labels": draft.labels,
            })
    except httpx.HTTPError as exc:
        raise RuntimeError("GitHub could not be reached. Try again later.") from exc
    if response.status_code == 403:
        raise PermissionError(
            "GitHub rejected the token (missing issues write permission or rate limited)."
        )
    if response.status_code == 404:
        raise PermissionError("Repository not found or the token cannot access it.")
    if response.status_code >= 400:
        raise RuntimeError(f"GitHub returned HTTP {response.status_code} while creating the issue.")
    data = response.json()
    return {
        "number": data.get("number"),
        "url": data.get("html_url"),
        "title": data.get("title"),
        "labels": [label.get("name") for label in data.get("labels") or []],
        "created": True,
    }
