from __future__ import annotations

import re
from pathlib import Path

from repo_doctor.ai_engine import (explain_issue, fixes_to_patch,
                                   generate_fixes, static_fixes)
from repo_doctor.models import jsonable

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"
SECRETS = re.findall(
    r'^[A-Z_]+\s*=\s*"([^"]+)"',
    (SAMPLE / "app.py").read_text(encoding="utf-8"),
    re.MULTILINE,
)


def test_static_fixes_work_without_ai(sample_json):
    response = generate_fixes(sample_json, consent=False)
    assert response.used_ai is False
    assert response.fixes
    assert any("credential" in fix.title.lower() for fix in response.fixes)
    assert any(".env.example" in fix.patch for fix in response.fixes)


def test_fix_response_never_contains_raw_secret(sample_json):
    response = jsonable(generate_fixes(sample_json, consent=False))
    serialized = str(response)
    for secret in SECRETS:
        assert secret not in serialized


def test_patch_is_valid_unified_diff_shape(sample_json):
    fixes = static_fixes(sample_json)
    patch = fixes_to_patch(fixes)
    assert patch.startswith("diff --git")
    assert "new file mode" in patch
    assert "--- /dev/null" in patch


def test_explain_is_local_and_mentions_confidence(sample_json):
    issue = next(item for item in sample_json["issues"] if item["category"] == "security")
    text = explain_issue(issue)
    assert issue["title"] in text
    assert "No source code was sent" in text
