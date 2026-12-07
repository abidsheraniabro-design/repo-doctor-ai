"""Markdown, self-contained HTML, SVG badge and share artifacts."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any

from .sanitize import redact_text

SEVERITY_COLORS = {
    "critical": "#fb7185",
    "high": "#fb923c",
    "medium": "#fbbf24",
    "low": "#60a5fa",
    "info": "#94a3b8",
}

SCORE_COLORS = [
    (90, "#5eead4"), (80, "#a3e635"), (70, "#fbbf24"),
    (60, "#fb923c"), (0, "#fb7185"),
]


def _safe(value: Any) -> str:
    return html.escape(redact_text(str(value or "")), quote=True)


def score_color(score: int) -> str:
    for threshold, color in SCORE_COLORS:
        if score >= threshold:
            return color
    return "#fb7185"


def _clean(value: Any) -> str:
    return redact_text(str(value or ""))


def badge_svg(overall: int, label: str = "Repo Health") -> str:
    color = score_color(overall)
    message = f"{overall}/100"
    label_width = 92
    message_width = 54
    total = label_width + message_width
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="28" role="img" aria-label="{_safe(label)}: {message}">
  <title>{_safe(label)}: {message}</title>
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#0b1120"/>
    <stop offset="1" stop-color="#131d33"/>
  </linearGradient>
  <clipPath id="r"><rect width="{total}" height="28" rx="7" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{label_width}" height="28" fill="#0b1120"/>
    <rect x="{label_width}" width="{message_width}" height="28" fill="{color}"/>
    <rect width="{total}" height="28" fill="url(#s)" opacity="0.35"/>
  </g>
  <g fill="#e2e8f0" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">
    <text x="{label_width / 2}" y="18">{_safe(label)}</text>
    <text x="{label_width + message_width / 2}" y="18" fill="#071018" font-weight="700">{message}</text>
  </g>
</svg>"""


def badge_markdown(report: dict[str, Any], origin: str = "") -> str:
    base = (origin or "https://YOUR_DEPLOYMENT").rstrip("/")
    url = f"{base}/api/scans/{report['id']}/badge.svg"
    target = f"{base}/report/{report['id']}"
    return f"[![Repo Health: {report['overall']}/100]({url})]({target})"


def _issue_bits(issue: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        _clean(issue.get("severity", "info")).upper(),
        _clean(issue.get("title")),
        _clean(issue.get("file") or ""),
        _clean(issue.get("line") or ""),
        _clean(issue.get("description")),
    )


def markdown_report(report: dict[str, Any], origin: str = "") -> str:
    repo = report.get("repo", {})
    name = _clean(repo.get("full_name") or repo.get("name") or "repository")
    lines = [
        f"# Repo Doctor AI report: {name}",
        "",
        f"**Health: {report.get('overall', 0)}/100** · Grade **{_clean(report.get('grade'))}** · "
        f"{_clean(report.get('verdict'))}",
        "",
        f"- Source: {_clean(repo.get('url') or repo.get('source') or 'upload')}",
        f"- Branch: {_clean(repo.get('branch') or 'default')}",
        f"- Scanned: {_clean(report.get('created_at'))}",
        f"- Files: {report.get('metrics', {}).get('files_scanned', 0)} · "
        f"Source files: {report.get('metrics', {}).get('source_files', 0)} · "
        f"Issues: {len(report.get('issues', []))}",
        "",
        "## Category scores",
        "",
        "| Category | Score | Weight |",
        "|---|---:|---:|",
    ]
    for category in report.get("categories", []):
        lines.append(
            f"| {_clean(category.get('label'))} | {category.get('score')} / 100 | "
            f"{category.get('weight')}% |"
        )

    lines += ["", "## Issues", ""]
    issues = report.get("issues", [])
    if not issues:
        lines.append("No issues were detected by the enabled analyzers.")
    current = None
    for issue in issues:
        if issue.get("severity") != current:
            current = issue.get("severity")
            lines += ["", f"### {str(current).title()}"]
        location = ""
        if issue.get("file"):
            location = f" — `{_clean(issue['file'])}" + (
                f":{issue['line']}" if issue.get("line") else "") + "`"
        lines.append(f"- **{_clean(issue.get('title'))}**{location}")
        lines.append(f"  {_clean(issue.get('description'))}")
        if issue.get("remediation"):
            lines.append(f"  _Fix:_ {_clean(issue.get('remediation'))}")
        lines.append(f"  _Confidence:_ {_clean(issue.get('confidence'))}")

    lines += [
        "", "## Add this badge", "",
        "```markdown",
        badge_markdown(report, origin),
        "```",
        "", "## Share this report", "",
        f"{origin or 'https://YOUR_DEPLOYMENT'}/report/{report['id']}",
        "",
        "> Static analysis can produce false positives. Review each finding before acting. "
        "Secret values are intentionally redacted.",
        "",
        "Generated by Repo Doctor AI.",
    ]
    return "\n".join(lines)


def _html_categories(report: dict[str, Any]) -> str:
    parts = []
    for category in report.get("categories", []):
        score = int(category.get("score", 0))
        color = score_color(score)
        parts.append(f"""
        <article class="cat">
          <div class="cat-head"><span>{_safe(category.get("label"))}</span>
            <strong style="color:{color}">{score}</strong></div>
          <div class="bar"><i style="width:{score}%;background:{color}"></i></div>
          <p>{_safe(category.get("summary"))}</p>
        </article>""")
    return "".join(parts)


def _html_issues(report: dict[str, Any]) -> str:
    parts = []
    for issue in report.get("issues", []):
        severity = _clean(issue.get("severity", "info")).lower()
        color = SEVERITY_COLORS.get(severity, "#94a3b8")
        location = ""
        if issue.get("file"):
            location = _safe(issue["file"]) + (
                f":{issue['line']}" if issue.get("line") else "")
        evidence = ""
        if issue.get("evidence"):
            evidence = f'<div class="evidence"><span>Evidence</span><code>{_safe(issue["evidence"])}</code></div>'
        remediation = ""
        if issue.get("remediation"):
            remediation = f'<div class="fix"><span>Recommended fix</span><p>{_safe(issue["remediation"])}</p></div>'
        parts.append(f"""
        <article class="issue" data-severity="{_safe(severity)}">
          <div class="issue-top">
            <span class="pill" style="--c:{color}">{_safe(severity)}</span>
            <span class="conf">{_safe(issue.get("confidence"))}</span>
          </div>
          <h3>{_safe(issue.get("title"))}</h3>
          <p class="loc">{location}</p>
          <p>{_safe(issue.get("description"))}</p>
          {evidence}{remediation}
        </article>""")
    return "".join(parts) or '<p class="empty">No issues detected by the enabled analyzers.</p>'


def html_report(report: dict[str, Any], origin: str = "") -> str:
    repo = report.get("repo", {})
    overall = int(report.get("overall", 0))
    color = score_color(overall)
    name = _safe(repo.get("full_name") or repo.get("name") or "repository")
    counts = {severity: sum(1 for issue in report.get("issues", [])
                            if issue.get("severity") == severity)
              for severity in ("critical", "high", "medium", "low", "info")}
    metrics = report.get("metrics", {})
    badge = badge_markdown(report, origin)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Repo Doctor AI — {name}</title>
<style>
:root{{color-scheme:dark;--bg:#070b14;--card:#0f172a;--line:#1e2a45;--muted:#94a3b8;--text:#e2e8f0;--accent:{color}}}
*{{box-sizing:border-box}} body{{margin:0;background:radial-gradient(1200px 600px at 15% -10%,#12304455,transparent),var(--bg);color:var(--text);font:15px/1.6 Inter,system-ui,-apple-system,Segoe UI,sans-serif}}
.wrap{{max-width:1080px;margin:0 auto;padding:32px 20px 64px}} a{{color:#5eead4}}
header{{display:flex;flex-wrap:wrap;justify-content:space-between;gap:20px;align-items:center;border-bottom:1px solid var(--line);padding-bottom:24px}}
.brand{{display:flex;gap:12px;align-items:center;font-weight:700;letter-spacing:-.02em}}
.logo{{display:grid;place-items:center;width:44px;height:44px;border-radius:14px;background:#0b2b2a;border:1px solid #134e4a;color:#5eead4;font-size:22px}}
h1{{font-size:clamp(28px,5vw,48px);letter-spacing:-.04em;margin:36px 0 8px;line-height:1.05}}
.muted{{color:var(--muted)}} .verdict{{font-size:18px;margin:0 0 28px}}
.hero{{display:grid;grid-template-columns:180px 1fr;gap:28px;align-items:center;background:linear-gradient(145deg,#0f172a,#0b1120);border:1px solid var(--line);border-radius:24px;padding:28px}}
.score{{font-size:64px;font-weight:800;letter-spacing:-.05em;line-height:1}} .score small{{font-size:16px;color:var(--muted);font-weight:500}}
.grade{{display:inline-block;margin-top:10px;padding:4px 12px;border-radius:99px;border:1px solid {color}55;color:{color};font-weight:700}}
.stats{{display:flex;flex-wrap:wrap;gap:18px;margin-top:16px;color:var(--muted);font-size:13px}}
.cats{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:14px;margin:28px 0}}
.cat{{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px}}
.cat-head{{display:flex;justify-content:space-between;font-weight:600}} .cat-head strong{{font-size:20px}}
.bar{{height:6px;background:#1e293b;border-radius:99px;margin:12px 0;overflow:hidden}} .bar i{{display:block;height:100%;border-radius:99px}}
.cat p{{margin:0;color:var(--muted);font-size:13px}}
.filters{{display:flex;gap:8px;flex-wrap:wrap;margin:20px 0}} button{{font:inherit;font-size:13px;color:var(--text);background:#131d33;border:1px solid var(--line);border-radius:99px;padding:7px 13px;cursor:pointer}} button.active{{border-color:#5eead4;color:#5eead4}}
.issue{{background:var(--card);border:1px solid var(--line);border-left:3px solid var(--c,#334155);border-radius:14px;padding:18px;margin:12px 0}}
.issue-top{{display:flex;gap:8px;align-items:center}} .pill{{font-size:11px;text-transform:uppercase;letter-spacing:.08em;font-weight:800;color:var(--c);border:1px solid color-mix(in srgb,var(--c) 45%,transparent);padding:3px 8px;border-radius:99px}}
.conf{{font-size:11px;color:var(--muted);border:1px solid var(--line);padding:3px 8px;border-radius:99px}}
.issue h3{{margin:12px 0 2px;font-size:17px}} .loc{{font-family:ui-monospace,monospace;color:var(--muted);font-size:12px;margin:0 0 8px}}
.issue p{{margin:8px 0;color:#cbd5e1}} .evidence,.fix{{background:#0a0f1c;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-top:10px}}
.evidence span,.fix span{{display:block;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.08em;margin-bottom:4px}}
code{{font-family:ui-monospace,monospace;font-size:12px;word-break:break-word}} .fix p{{margin:0}}
.empty{{color:var(--muted)}} .note{{border:1px solid var(--line);background:#0b1120;border-radius:14px;padding:16px;color:var(--muted);margin-top:28px}}
pre{{background:#0a0f1c;border:1px solid var(--line);border-radius:12px;padding:14px;overflow:auto;font-size:12px}}
footer{{margin-top:40px;border-top:1px solid var(--line);padding-top:18px;color:var(--muted);font-size:12px}}
@media(max-width:640px){{.hero{{grid-template-columns:1fr;gap:12px;padding:20px}}.score{{font-size:52px}}.wrap{{padding-top:20px}}}}
@media(prefers-reduced-motion:no-preference){{.issue,.cat{{animation:rise .4s ease both}}@keyframes rise{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}}}
</style></head><body><div class="wrap">
<header><div class="brand"><span class="logo">✚</span><span>REPO DOCTOR AI</span></div>
<a href="{_safe(repo.get("url") or "#")}">View repository ↗</a></header>
<h1>{name}</h1>
<p class="verdict">{_safe(report.get("verdict"))}</p>
<section class="hero"><div><div class="score" style="color:{color}">{overall}<small>/100</small></div>
<span class="grade">Grade {_safe(report.get("grade"))}</span></div>
<div><strong>Repository health report</strong>
<p class="muted">Real static analysis of the repository contents. No code was executed.</p>
<div class="stats"><span>{metrics.get("files_scanned", 0)} files</span><span>{metrics.get("source_files", 0)} source files</span><span>{metrics.get("total_lines", 0):,} lines</span><span>{len(report.get("issues", []))} findings</span></div>
</div></section>
<h2>Category scores</h2><section class="cats">{_html_categories(report)}</section>
<h2>Findings</h2>
<div class="filters"><button class="active" data-filter="all">All {len(report.get("issues", []))}</button>
<button data-filter="critical">Critical {counts["critical"]}</button><button data-filter="high">High {counts["high"]}</button><button data-filter="medium">Medium {counts["medium"]}</button><button data-filter="low">Low {counts["low"]}</button></div>
{_html_issues(report)}
<h2>Share</h2>
<p>Add this badge to your README:</p><pre>{_safe(badge)}</pre>
<div class="note">Static analysis can produce false positives. Treat findings as guidance, verify each one, and rotate any real credential. Secret values are intentionally redacted. Report ID: {_safe(report.get("id"))}.</div>
<footer>Generated by Repo Doctor AI · {_safe(report.get("created_at"))}</footer></div>
<script>
const buttons=[...document.querySelectorAll('[data-filter]')];
const issues=[...document.querySelectorAll('.issue')];
buttons.forEach(b=>b.addEventListener('click',()=>{{
 buttons.forEach(x=>x.classList.remove('active'));b.classList.add('active');
 const f=b.dataset.filter;issues.forEach(i=>{{i.hidden=f!=='all'&&i.dataset.severity!==f;}});
}}));
</script></body></html>"""


def download_name(report: dict[str, Any], extension: str) -> str:
    repo = (report.get("repo") or {}).get("full_name") or "report"
    safe = "".join(char if char.isalnum() or char in "-_." else "-" for char in repo)
    return f"{safe}-repo-doctor.{extension}"


def generated_at() -> str:
    return datetime.now().isoformat(timespec="seconds")
