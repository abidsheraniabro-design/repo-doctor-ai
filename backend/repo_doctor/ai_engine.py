"""Optional AI provider integration plus deterministic fix templates.

The app is fully useful without an API key. When AI is enabled, snippets are
only sent after explicit consent and are redacted first. No provider is ever
allowed to write files: every result is a reviewable patch.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx

from .config import settings
from .models import AIFix, AIFixResponse
from .sanitize import redact_evidence, redact_text

DEFAULT_MODELS = {
    "openai": "gpt-4o-mini",
    "gemini": "gemini-2.5-flash",
    "anthropic": "claude-3-5-haiku-latest",
    "ollama": "qwen2.5-coder:7b",
}

SYSTEM_PROMPT = """You are a senior security and code-quality reviewer.
Return ONLY JSON: {"fixes":[{"issue_id":"...","title":"...","explanation":"...",
"patch":"unified diff or empty","risk":"low|medium|high"}]}.
Rules: never repeat a secret value; use environment variables for credentials;
keep patches minimal; do not invent files that were not described; no markdown fences."""


def ai_status() -> dict[str, Any]:
    return settings.public_ai_status()


def _extract_json(text: str) -> dict[str, Any]:
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    candidate = fence.group(1) if fence else text
    start, end = candidate.find("{"), candidate.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON object")
    data = json.loads(candidate[start:end + 1])
    if not isinstance(data, dict):
        raise ValueError("not an object")
    return data


def _call_openai(messages: list[dict[str, str]]) -> str:
    base = settings.ai_base_url or {
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
        "ollama": "http://127.0.0.1:11434/v1",
    }.get(settings.ai_provider)
    if not base:
        raise RuntimeError("unsupported provider")
    model = settings.ai_model or DEFAULT_MODELS.get(settings.ai_provider, "")
    headers = {"Content-Type": "application/json"}
    if settings.ai_key:
        headers["Authorization"] = f"Bearer {settings.ai_key}"
    payload = {
        "model": model, "messages": messages, "temperature": 0.2,
        "max_tokens": settings.ai_max_tokens, "stream": False,
    }
    with httpx.Client(timeout=settings.ai_timeout) as client:
        response = client.post(f"{base.rstrip('/')}/chat/completions",
                               headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    return str(data["choices"][0]["message"]["content"])


def _call_anthropic(messages: list[dict[str, str]]) -> str:
    model = settings.ai_model or DEFAULT_MODELS["anthropic"]
    system = "\n\n".join(message["content"] for message in messages
                         if message["role"] == "system")
    user_messages = [message for message in messages if message["role"] != "system"]
    with httpx.Client(timeout=settings.ai_timeout) as client:
        response = client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.ai_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={"model": model, "max_tokens": settings.ai_max_tokens,
                  "system": system, "messages": user_messages},
        )
        response.raise_for_status()
        data = response.json()
    return "".join(block.get("text", "") for block in data.get("content", []))


def _ai_fixes(report: dict[str, Any], issues: list[dict[str, Any]]) -> list[AIFix]:
    prompt_issues = []
    for issue in issues[:8]:
        prompt_issues.append({
            "id": issue.get("id"), "title": issue.get("title"),
            "severity": issue.get("severity"), "file": issue.get("file"),
            "line": issue.get("line"),
            "description": redact_text(str(issue.get("description") or ""))[:500],
            "remediation": redact_text(str(issue.get("remediation") or ""))[:400],
            "snippet": redact_evidence(str(issue.get("snippet") or ""), 700),
        })
    repository = {
        "owner": (report.get("repo") or {}).get("owner", ""),
        "name": (report.get("repo") or {}).get("name", ""),
        "description": redact_text(str((report.get("repo") or {}).get("description") or ""))[:240],
    }
    user = json.dumps({
        "repository": repository,
        "health": report.get("overall"),
        "issues": prompt_issues,
    }, ensure_ascii=False)[:18_000]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]
    content = _call_anthropic(messages) if settings.ai_provider == "anthropic" else _call_openai(messages)
    data = _extract_json(content)
    fixes: list[AIFix] = []
    for item in (data.get("fixes") or [])[:8]:
        if not isinstance(item, dict) or not item.get("issue_id"):
            continue
        risk = str(item.get("risk") or "medium").lower()
        patch = str(item.get("patch") or "")[:8000]
        fixes.append(AIFix(
            issue_id=str(item["issue_id"])[:200],
            title=redact_text(str(item.get("title") or "AI suggestion"))[:200],
            explanation=redact_text(str(item.get("explanation") or "Review the suggested change."))[:3000],
            patch=redact_text(patch),
            language="diff" if patch.lstrip().startswith(("diff --git", "---")) else "text",
            risk=risk if risk in {"low", "medium", "high"} else "medium",
            source="ai",
        ))
    if not fixes:
        raise ValueError("empty AI response")
    return fixes


def _new_file_patch(path: str, content: str, mode: str = "100644") -> str:
    lines = content.splitlines() or [""]
    body = "\n".join("+" + line for line in lines)
    return (
        f"diff --git a/{path} b/{path}\n"
        f"new file mode {mode}\n"
        "--- /dev/null\n"
        f"+++ b/{path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
        f"{body}\n"
    )


def _remove_line_patch(path: str, line: int, snippet: str) -> str:
    statement = snippet.splitlines()[0] if snippet else ""
    if not statement:
        return ""
    return (
        f"diff --git a/{path} b/{path}\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        f"@@ -{line},1 +{line},0 @@\n"
        f"-{statement}\n"
    )


def _readme_content(report: dict[str, Any]) -> str:
    draft = (report.get("readme") or {}).get("markdown") or ""
    if draft:
        return draft.replace("REPLACE_WITH_HEALTH_BADGE", "")
    repo = report.get("repo", {})
    return (
        f"# {repo.get('name') or 'Project'}\n\n"
        f"{repo.get('description') or 'Describe the project here.'}\n\n"
        "## Installation\n\n```sh\n# add install command\n```\n\n"
        "## Usage\n\n```sh\n# add usage command\n```\n\n"
        "## License\n\nSee LICENSE.\n"
    )


def _test_skeleton(module: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9_]", "_", module)
    return (
        f"import pytest\n\n\n"
        f"def test_{safe}_smoke():\n"
        f"    # import the module and exercise its smallest public behaviour\n"
        f"    assert True\n"
    )


def _gitignore(snapshot_languages: list[str] | None = None) -> str:
    return (
        "# Secrets\n.env\n.env.*\n!.env.example\n*.pem\n*.key\n\n"
        "# Python\n__pycache__/\n*.py[cod]\n.venv/\n.pytest_cache/\n.coverage\n\n"
        "# Node\nnode_modules/\ndist/\n.next/\n*.log\n\n"
        "# Editors / OS\n.DS_Store\n.idea/\n.vscode/\n"
    )


def static_fixes(report: dict[str, Any]) -> list[AIFix]:
    issues: list[dict[str, Any]] = report.get("issues", [])
    fixes: list[AIFix] = []
    seen_titles: set[str] = set()

    def add(issue: dict[str, Any], title: str, explanation: str, patch: str = "",
            risk: str = "medium", language: str = "diff") -> None:
        key = f"{title}:{issue.get('file')}"
        if key in seen_titles or len(fixes) >= 8:
            return
        seen_titles.add(key)
        fixes.append(AIFix(
            issue_id=str(issue.get("id") or ""), title=title,
            explanation=explanation, patch=patch,
            language=language if patch else "text", risk=risk, source="static",
        ))

    for issue in issues:
        title = str(issue.get("title") or "")
        category = str(issue.get("category") or "")
        if len(fixes) >= 8:
            break

        if category == "security" and ("secret" in title.lower() or
                                       "credential" in title.lower() or
                                       "key committed" in title.lower()):
            env_lines = "# Replace these with real values in your local environment\n"
            name = re.sub(r"[^A-Z0-9]+", "_", title.upper()).strip("_")[:40] or "SECRET"
            env_lines += f"{name}=\n"
            patch = _new_file_patch(".env.example", env_lines)
            patch += _new_file_patch(".gitignore", _gitignore())
            add(issue, "Remove the credential from git and load it from the environment",
                "Rotate the credential first, then remove it from the working tree and git "
                "history. Add .env to .gitignore and document the variable in .env.example. "
                "The actual value is never included in this suggestion.",
                patch, risk="high")
            continue

        if "unused import" in title.lower():
            line = int(issue.get("line") or 0)
            snippet = str(issue.get("snippet") or "")
            if line and snippet and str(issue.get("file") or ""):
                patch = _remove_line_patch(str(issue["file"]), line, snippet)
                add(issue, "Remove the unused import",
                    "Delete the unreferenced import. Run tests and the linter afterwards; "
                    "dynamic usage via globals() cannot be detected statically.",
                    patch, risk="low")
                continue

        if category == "documentation" and ("no readme" in title.lower()):
            content = _readme_content(report)
            add(issue, "Add a project README",
                "Create a README with a description, installation, usage, testing, "
                "contributing and license sections. Replace every placeholder before merging.",
                _new_file_patch("README.md", content), risk="low")
            continue

        if category == "testing" and "no automated tests" in title.lower():
            source_issue = next((candidate for candidate in issues
                                 if candidate.get("category") == "testing"
                                 and (candidate.get("meta") or {}).get("module")), None)
            module = ((source_issue or {}).get("meta") or {}).get("module") or "app"
            add(issue, "Add a first test module",
                "Start with a smoke test around the smallest public behaviour, then add "
                "regression tests for bugs you fix.",
                _new_file_patch(f"tests/test_{re.sub(r'[^a-zA-Z0-9_]', '_', module)}.py",
                                _test_skeleton(module)), risk="low")
            continue

        if category == "structure" and "gitignore" in title.lower():
            add(issue, "Add a .gitignore",
                "Ignore build output, caches, local environments and secret files before "
                "they are committed.",
                _new_file_patch(".gitignore", _gitignore()), risk="low")
            continue

        if category == "dependencies" and "outdated" in title.lower():
            meta = issue.get("meta") or {}
            command = meta.get("command") or "Update the dependency to the latest release."
            risk = "medium" if issue.get("severity") in {"medium", "high"} else "low"
            add(issue, f"Update {meta.get('package', 'the dependency')}",
                f"Review the changelog, then run:\n\n    {command}\n\n"
                "Re-run the test suite. A patch is not generated because the declared range "
                "and lockfile determine the exact diff.",
                risk=risk)
            continue

        if category == "dependencies" and "vulnerable" in title.lower():
            meta = issue.get("meta") or {}
            add(issue, f"Patch vulnerable {meta.get('package', 'dependency')}",
                f"Advisory: {meta.get('advisory', 'see OSV')} ({meta.get('url', '')}).\n"
                "Upgrade to a fixed release, regenerate the lockfile, and re-run tests. "
                "If no fixed version exists, document the mitigation.",
                "", risk="high")
            continue

        if "dockerfile" in title.lower():
            add(issue, "Harden the container image",
                "Add a dedicated non-root user and pin the base image to a version or digest. "
                "Rebuild and scan the image after the change.", "", risk="medium")
            continue

        if category in {"quality", "maintainability", "cicd", "structure"}:
            remediation = str(issue.get("remediation") or "Refactor the flagged code.")
            add(issue, f"Address: {title}", remediation, "", risk="low")

    if not fixes:
        fixes.append(AIFix(
            issue_id="none",
            title="No automatic fix suggestions",
            explanation="The enabled analyzers did not produce an issue that has a safe "
                        "template fix. Review the report manually or enable an AI provider.",
            risk="low", source="static",
        ))
    return fixes


def generate_fixes(report: dict[str, Any], consent: bool = False) -> AIFixResponse:
    issues = report.get("issues", [])
    notes: list[str] = []
    used_ai = False
    provider = settings.ai_provider or "static"
    model = settings.ai_model or DEFAULT_MODELS.get(settings.ai_provider, "")

    if settings.ai_enabled and consent:
        try:
            fixes = _ai_fixes(report, issues)
            used_ai = True
            notes.append("AI-generated patches are suggestions. Review every line before applying.")
        except Exception as exc:  # never leak keys or full provider responses
            notes.append(f"AI provider unavailable ({exc.__class__.__name__}); showing static fixes.")
            fixes = static_fixes(report)
    else:
        fixes = static_fixes(report)
        if settings.ai_enabled and not consent:
            notes.append("AI is configured but consent was not granted; only local static fixes were used.")
        elif not settings.ai_enabled:
            notes.append("No AI provider configured. These fixes come from local rules.")

    notes.append("No repository files were modified. Download the patch, review it, then apply it yourself.")
    return AIFixResponse(
        scan_id=str(report.get("id") or ""),
        provider=provider,
        model=model if used_ai else "",
        used_ai=used_ai,
        consent=bool(consent),
        generated_at=datetime.now(timezone.utc),
        fixes=fixes,
        notes=notes,
    )


def explain_issue(issue: dict[str, Any]) -> str:
    """Deterministic explanation used when no consent is given."""
    parts = [
        f"**{issue.get('title', 'Finding')}** ({issue.get('severity', 'info')}, "
        f"{issue.get('confidence', 'potential')})",
        "",
        str(issue.get("description") or ""),
    ]
    if issue.get("file"):
        parts += ["", f"Location: `{issue['file']}`"
                  + (f":{issue['line']}" if issue.get("line") else "")]
    if issue.get("remediation"):
        parts += ["", f"Recommended fix: {issue['remediation']}"]
    parts += ["", "No source code was sent to an AI provider for this explanation."]
    return redact_text("\n".join(parts))


def fixes_to_patch(fixes: list[AIFix]) -> str:
    chunks = [fix.patch.rstrip() for fix in fixes
              if fix.patch and fix.patch.lstrip().startswith(("diff --git", "---"))]
    if not chunks:
        return ""
    return "\n\n".join(chunks) + "\n"
