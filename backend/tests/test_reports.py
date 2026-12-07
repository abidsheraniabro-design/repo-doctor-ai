from __future__ import annotations

import json
import re
from pathlib import Path

from repo_doctor.report_generator import (badge_markdown, badge_svg,
                                          html_report, markdown_report)

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"
RAW = re.search(r'SERVICE_API_KEY\s*=\s*"([^"]+)"', (SAMPLE / "app.py").read_text(encoding="utf-8")).group(1)


def test_markdown_report_contains_score_and_badge(sample_json):
    markdown = markdown_report(sample_json, "https://example.test")
    assert f"{sample_json['overall']}/100" in markdown
    assert "Category scores" in markdown
    assert "README.md" in markdown
    assert "https://example.test/api/scans/" in markdown


def test_html_report_is_self_contained_and_escaped(sample_json):
    html = html_report(sample_json, "https://example.test")
    assert "<!doctype html>" in html.lower()
    assert "Repo Doctor AI" in html
    assert "http://" not in html.split("</style>")[0]
    assert RAW not in html
    assert "<script src=" not in html


def test_badge_svg_has_label_and_score(sample_json):
    svg = badge_svg(sample_json["overall"])
    assert svg.startswith("<svg")
    assert f"{sample_json['overall']}/100" in svg
    assert "Repo Health" in svg


def test_badge_markdown_points_to_report(sample_json):
    markdown = badge_markdown(sample_json, "https://example.test/")
    assert "https://example.test/api/scans/" in markdown
    assert "https://example.test/report/" in markdown
    assert "badge.svg" in markdown


def test_report_has_no_unredacted_secret(sample_json):
    assert RAW not in json.dumps(sample_json)
    assert RAW not in markdown_report(sample_json)
    assert RAW not in html_report(sample_json)
