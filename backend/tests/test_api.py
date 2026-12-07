from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import pytest

try:  # FastAPI/Pydantic cannot run on every platform (e.g. some Android builds).
    from fastapi.testclient import TestClient  # noqa: E402
    from repo_doctor.main import app  # noqa: E402
except Exception as exc:  # pragma: no cover - platform dependent
    pytest.skip(f"FastAPI test stack unavailable: {exc.__class__.__name__}", allow_module_level=True)

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"
RAW = re.search(r'SERVICE_API_KEY\s*=\s*"([^"]+)"', (SAMPLE / "app.py").read_text(encoding="utf-8")).group(1)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def scan(client):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in SAMPLE.rglob("*"):
            if path.is_file():
                archive.write(path, Path("demo") / path.relative_to(SAMPLE))
    response = client.post(
        "/api/scan/upload",
        files={"file": ("demo.zip", buffer.getvalue(), "application/zip")},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_config(client):
    data = client.get("/api/config").json()
    assert data["ai"]["consent_required"] is True
    assert data["limits"]["max_upload_mb"] >= 1
    assert data["github"]["drafts_available"] is True


def test_invalid_upload(client):
    response = client.post("/api/scan/upload", files={"file": ("x.txt", b"hello", "text/plain")})
    assert response.status_code == 400


def test_url_validation(client):
    response = client.post("/api/scan/url", json={"url": "https://gitlab.com/a/b"})
    assert response.status_code == 400


def test_scan_stored_and_retrievable(client, scan):
    assert 0 <= scan["overall"] <= 100
    assert RAW not in json.dumps(scan)
    stored = client.get(f"/api/scans/{scan['id']}")
    assert stored.status_code == 200
    assert stored.json()["repo"]["full_name"] == "demo"


def test_reports_and_badge(client, scan):
    scan_id = scan["id"]
    markdown = client.get(f"/api/scans/{scan_id}/markdown")
    assert markdown.status_code == 200
    assert RAW not in markdown.text
    html = client.get(f"/api/scans/{scan_id}/html")
    assert html.status_code == 200
    assert RAW not in html.text
    badge = client.get(f"/api/scans/{scan_id}/badge.svg")
    assert badge.status_code == 200
    assert badge.headers["content-type"].startswith("image/svg+xml")
    readme = client.get(f"/api/scans/{scan_id}/readme")
    assert readme.status_code == 200
    assert "Installation" in readme.text


def test_fixes_and_patch(client, scan):
    response = client.post(f"/api/scans/{scan['id']}/fixes", json={"consent": False})
    assert response.status_code == 200
    data = response.json()
    assert data["used_ai"] is False
    assert data["fixes"]
    patch = client.get(f"/api/scans/{scan['id']}/patch")
    assert patch.status_code == 200
    assert patch.text.startswith("diff --git")


def test_github_issue_requires_github_source(client, scan):
    draft = client.get(f"/api/scans/{scan['id']}/github/issue")
    assert draft.status_code == 400
    created = client.post(f"/api/scans/{scan['id']}/github/issue", json={"confirm": True})
    assert created.status_code == 400


def test_unknown_report(client):
    assert client.get("/api/scans/doesnotexist").status_code == 404
