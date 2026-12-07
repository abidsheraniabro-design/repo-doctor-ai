from __future__ import annotations

import io
import zipfile

import pytest

from repo_doctor.repository_manager import (RepositoryError, parse_github_url,
                                            workspace_from_zip_bytes)


def test_parse_github_url_accepts_common_forms():
    assert parse_github_url("https://github.com/owner/repo") == ("owner", "repo")
    assert parse_github_url("github.com/owner/repo.git") == ("owner", "repo")
    assert parse_github_url("https://www.github.com/owner/repo/tree/main") == ("owner", "repo")


@pytest.mark.parametrize("url", [
    "https://gitlab.com/owner/repo",
    "https://github.com/owner",
    "https://github.com/owner/../repo",
    "file:///etc/passwd",
    "not a url",
])
def test_parse_github_url_rejects_unsafe_values(url):
    with pytest.raises(RepositoryError):
        parse_github_url(url)


def test_zip_path_traversal_is_skipped():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repo/ok.py", "print('ok')\n")
        archive.writestr("repo/../../escape.txt", "escaped")
        archive.writestr("/absolute.txt", "absolute")
    with workspace_from_zip_bytes(buffer.getvalue(), "demo.zip") as workspace:
        files = [workspace.rel(path) for path in workspace.files()]
        assert any(path.endswith("ok.py") for path in files)
        assert all("escape" not in path for path in files)
        assert all(not path.startswith("/") for path in files)
        assert "absolute.txt" not in files


def test_zip_without_safe_files_fails():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("../escape.txt", "escaped")
    with pytest.raises(RepositoryError):
        with workspace_from_zip_bytes(buffer.getvalue(), "demo.zip"):
            pass


def test_upload_must_be_zip():
    with pytest.raises(RepositoryError):
        with workspace_from_zip_bytes(b"not a zip", "demo.zip"):
            pass


def test_workspace_is_removed_after_use():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repo/app.py", "print('ok')\n")
    with workspace_from_zip_bytes(buffer.getvalue(), "demo.zip") as workspace:
        root = workspace.root
        assert root.is_dir()
    assert not root.exists()


def test_zip_with_wrapper_folder_still_finds_manifests():
    import io
    import json
    import zipfile

    from repo_doctor.models import jsonable
    from repo_doctor.orchestrator import scan_zip

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("project/app.py", "print('ok')\n")
        archive.writestr("project/requirements.txt", "flask==0.12.2\n")
    payload = jsonable(scan_zip(buffer.getvalue(), "project.zip", offline=True))
    assert payload["metrics"]["packages"] == 1
    assert any("flask" in issue["title"] for issue in payload["issues"]
               if issue["category"] == "dependencies")
