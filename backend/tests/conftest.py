from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

_TEMP = Path(tempfile.mkdtemp(prefix="repo-doctor-tests-"))
os.environ["RD_DB_PATH"] = str(_TEMP / "test.db")
os.environ["RD_TEMP_ROOT"] = str(_TEMP / "workspaces")
os.environ["RD_OFFLINE"] = "1"
os.environ["RD_ALLOW_SELF_SCAN"] = "1"
os.environ["RD_PUBLIC_BASE_URL"] = "https://example.test"
os.environ.pop("GITHUB_TOKEN", None)
os.environ.pop("RD_GITHUB_WRITE", None)

import pytest  # noqa: E402

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"


@pytest.fixture(scope="session")
def sample_report():
    from repo_doctor.orchestrator import scan_path

    return scan_path(SAMPLE, offline=True)


@pytest.fixture(scope="session")
def sample_json(sample_report):
    from repo_doctor.models import jsonable

    return jsonable(sample_report)


@pytest.fixture(scope="session")
def sample_zip() -> bytes:
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in SAMPLE.rglob("*"):
            if path.is_file():
                archive.write(path, Path("demo") / path.relative_to(SAMPLE))
    return buffer.getvalue()


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TEMP, ignore_errors=True)
