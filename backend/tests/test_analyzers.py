from __future__ import annotations

import json
import re
from pathlib import Path

from repo_doctor.models import SEVERITY_ORDER
from repo_doctor.utils import iter_files

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"


def _raw_sample_secrets() -> list[str]:
    text = (SAMPLE / "app.py").read_text(encoding="utf-8")
    values = re.findall(r'^[A-Z_]+\s*=\s*"([^"]+)"', text, re.MULTILINE)
    env = (SAMPLE / ".env").read_text(encoding="utf-8")
    values += [line.split("=", 1)[1] for line in env.splitlines()
               if line and not line.startswith("#") and "=" in line]
    return values


RAW_SECRETS = _raw_sample_secrets()


def test_scan_produces_scores_in_range(sample_json):
    assert 0 <= sample_json["overall"] <= 100
    assert sample_json["grade"] in {"A", "B", "C", "D", "F"}
    assert sample_json["categories"]
    assert sum(category["weight"] for category in sample_json["categories"]) == 100
    for category in sample_json["categories"]:
        assert 0 <= category["score"] <= 100


def test_expected_real_findings_are_detected(sample_json):
    titles = {issue["title"] for issue in sample_json["issues"]}
    assert any("credential-like assignment" in title.lower() for title in titles)
    assert any("eval()" in title for title in titles)
    assert any("shell=True" in title for title in titles)
    assert any("No automated tests" in title for title in titles)
    assert any("No CI/CD" in title for title in titles)
    assert any("installation instructions" in title for title in titles)


def test_issues_are_sorted_by_severity(sample_json):
    ranks = [SEVERITY_ORDER[issue["severity"]] for issue in sample_json["issues"]]
    assert ranks == sorted(ranks)


def test_no_raw_secret_appears_in_report(sample_json):
    serialized = json.dumps(sample_json)
    for secret in RAW_SECRETS:
        assert secret not in serialized
    redacted = [issue for issue in sample_json["issues"]
                if "redacted" in issue["evidence"].lower()
                or "withheld" in issue["evidence"].lower()]
    assert redacted


def test_metrics_are_measured_not_invented(sample_json):
    metrics = sample_json["metrics"]
    assert metrics["files_scanned"] >= 1
    assert metrics["source_files"] >= 1
    assert metrics["duration_ms"] >= 0
    assert metrics["languages"]
    assert metrics["offline"] is True


def test_scanner_skips_binary_and_dependency_folders(tmp_path):
    (tmp_path / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    folder = tmp_path / "node_modules" / "pkg"
    folder.mkdir(parents=True)
    (folder / "index.js").write_text("eval(x)\n", encoding="utf-8")
    names = {path.name for path in iter_files(tmp_path)}
    assert "app.py" in names
    assert "image.png" in names
    assert "index.js" not in names


def test_explicit_exclude_skips_fixture_prefix(tmp_path):
    source = tmp_path / "src"
    source.mkdir()
    (source / "app.py").write_text("print('ok')\n", encoding="utf-8")
    fixture = tmp_path / "samples" / "demo"
    fixture.mkdir(parents=True)
    (fixture / "unsafe.py").write_text("eval('x')\n", encoding="utf-8")
    paths = {path.relative_to(tmp_path).as_posix()
             for path in iter_files(tmp_path, exclude={"samples/demo"})}
    assert paths == {"src/app.py"}
