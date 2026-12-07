from __future__ import annotations

from repo_doctor.github_integration import issue_draft, pr_draft


def _github_payload(sample_json):
    payload = dict(sample_json)
    payload["repo"] = {
        **payload["repo"],
        "owner": "acme",
        "name": "unhealthy-api",
        "full_name": "acme/unhealthy-api",
        "url": "https://github.com/acme/unhealthy-api",
        "source": "github",
        "branch": "main",
    }
    return payload


def test_issue_draft_is_markdown_with_report_link(sample_json):
    draft = issue_draft(_github_payload(sample_json), "https://doctor.example")
    assert "Repo Doctor AI report" in draft.body
    assert "Repo Doctor:" in draft.title
    assert f"https://doctor.example/report/{sample_json['id']}" in draft.body
    assert "\n\n### Category scores" in draft.body
    assert "repo-doctor" in draft.labels
    assert "security" in draft.labels
    assert draft.branch_suggestion.startswith("repo-doctor/fixes-")


def test_pr_draft_contains_patch_and_warnings(sample_json):
    from repo_doctor.ai_engine import generate_fixes
    from repo_doctor.models import jsonable

    fixes = jsonable(generate_fixes(sample_json, consent=False))["fixes"]
    draft = pr_draft(_github_payload(sample_json), fixes, "https://doctor.example")
    assert "Draft fixes" in draft.title
    assert draft.patch and draft.patch.startswith("diff --git")
    assert "never pushes" in draft.body.lower()
    assert fixes[0]["title"] in draft.body


def test_draft_has_no_raw_sample_secret(sample_json):
    import re
    from pathlib import Path

    sample = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"
    raw = re.search(r'SERVICE_API_KEY\s*=\s*"([^"]+)"', (sample / "app.py").read_text(encoding="utf-8")).group(1)
    draft = issue_draft(_github_payload(sample_json), "https://doctor.example")
    assert raw not in draft.body
    assert "correct-horse-battery-staple-42" not in draft.body
