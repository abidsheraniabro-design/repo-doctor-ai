"""Fetch, validate, and unpack repositories without executing anything."""

from __future__ import annotations

import io
import re
import shutil
import tarfile
import tempfile
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Iterator
from urllib.parse import quote, urlparse

import httpx

from .config import settings
from .models import RepoInfo
from .utils import IGNORED_DIRS, iter_files, relative


class RepositoryError(RuntimeError):
    """The repository could not be fetched or safely unpacked."""


@dataclass
class RepoWorkspace:
    root: Path
    info: RepoInfo
    temporary: bool = False

    def files(self):
        return iter_files(self.root)

    def rel(self, path: Path) -> str:
        return relative(self.root, path)


@contextmanager
def workspace_from_path(path: Path, source: str = "local") -> Iterator[RepoWorkspace]:
    root = Path(path).expanduser().resolve()
    if not root.is_dir():
        raise RepositoryError(f"folder not found: {root}")
    info = RepoInfo(name=root.name or "repository", full_name=root.name or "repository",
                    source=source)  # type: ignore[arg-type]
    yield RepoWorkspace(root=root, info=info, temporary=False)


def parse_github_url(value: str) -> tuple[str, str]:
    raw = (value or "").strip()
    if raw.startswith("github.com/"):
        raw = "https://" + raw
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in {
        "github.com", "www.github.com"
    }:
        raise RepositoryError("Only public github.com repository URLs are supported.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        raise RepositoryError("The GitHub URL must look like github.com/owner/repository.")
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}", owner):
        raise RepositoryError("Invalid GitHub owner name.")
    if not re.fullmatch(r"[A-Za-z0-9._-]{1,100}", repo) or repo in {".", ".."}:
        raise RepositoryError("Invalid GitHub repository name.")
    return owner, repo


def _github_headers() -> dict[str, str]:
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"
    return headers


def _repo_metadata(owner: str, repo: str) -> dict:
    url = f"https://api.github.com/repos/{owner}/{repo}"
    try:
        with httpx.Client(timeout=settings.http_timeout, headers=_github_headers(),
                          follow_redirects=True) as client:
            response = client.get(url)
        if response.status_code == 200:
            return response.json()
        if response.status_code == 404:
            raise RepositoryError("Repository not found (or it is private).")
    except httpx.HTTPError:
        return {}
    return {}


def _safe_member(name: str, prefix: str) -> PurePosixPath | None:
    raw = name.replace("\\", "/")
    if not raw or "\x00" in raw or raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        return None
    cleaned = raw.strip("/")
    if not cleaned:
        return None
    path = PurePosixPath(cleaned)
    if path.is_absolute() or any(part in {"..", ""} for part in path.parts):
        return None
    if prefix and path.parts and path.parts[0] == prefix:
        path = PurePosixPath(*path.parts[1:])
    if not path.parts:
        return None
    if any(part in IGNORED_DIRS for part in path.parts):
        return None
    return path


def _common_prefix(names: list[str]) -> str:
    cleaned = [name.replace("\\", "/").strip("/") for name in names if name.strip("/")]
    if not cleaned:
        return ""
    first_parts = {name.split("/")[0] for name in cleaned}
    if len(first_parts) != 1:
        return ""
    prefix = first_parts.pop()
    if all("/" in name for name in cleaned):
        return prefix
    return ""


def _write_member(destination: Path, rel: PurePosixPath, stream, size: int) -> None:
    root = destination.resolve()
    target = destination.joinpath(*rel.parts).resolve()
    if target != root and root not in target.parents:
        raise RepositoryError("Unsafe path in archive.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("wb") as handle:
        copied = 0
        while True:
            chunk = stream.read(64 * 1024)
            if not chunk:
                break
            copied += len(chunk)
            if copied > size:
                raise RepositoryError("Archive member exceeded its declared size.")
            handle.write(chunk)


def _extract_tar(archive: Path, destination: Path) -> None:
    try:
        handle = tarfile.open(archive, mode="r:gz")
    except (tarfile.TarError, OSError) as exc:
        raise RepositoryError("The repository archive is not a valid tar.gz file.") from exc

    with handle:
        members = handle.getmembers()
        prefix = _common_prefix([member.name for member in members])
        total = 0
        count = 0
        for member in members:
            if not member.isfile():
                continue  # symlinks, devices and hard links are never extracted
            rel = _safe_member(member.name, prefix)
            if rel is None:
                continue
            if member.size > settings.max_file_bytes:
                continue
            total += member.size
            count += 1
            if total > settings.max_uncompressed_bytes:
                raise RepositoryError("Repository is larger than the uncompressed limit.")
            if count > settings.max_files:
                raise RepositoryError("Repository contains too many files.")
            stream = handle.extractfile(member)
            if stream is None:
                continue
            _write_member(destination, rel, stream, member.size)


def _extract_zip(archive: Path, destination: Path) -> None:
    try:
        handle = zipfile.ZipFile(archive)
    except (zipfile.BadZipFile, OSError) as exc:
        raise RepositoryError("Upload a valid .zip archive.") from exc

    with handle:
        infos = handle.infolist()
        prefix = _common_prefix([info.filename for info in infos])
        total = 0
        count = 0
        for info in infos:
            if info.is_dir():
                continue
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                continue  # symlink
            if info.flag_bits & 0x1:
                raise RepositoryError("Encrypted archives are not supported.")
            rel = _safe_member(info.filename, prefix)
            if rel is None:
                continue
            if info.file_size > settings.max_file_bytes:
                continue
            total += info.file_size
            count += 1
            if total > settings.max_uncompressed_bytes:
                raise RepositoryError("Archive is larger than the uncompressed limit.")
            if count > settings.max_files:
                raise RepositoryError("Archive contains too many files.")
            with handle.open(info) as stream:
                _write_member(destination, rel, stream, info.file_size)


def _count_files(root: Path) -> int:
    return sum(1 for _ in root.rglob("*") if _.is_file() and not _.is_symlink())


def _new_temp() -> Path:
    settings.temp_root.mkdir(parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix="rd-scan-", dir=settings.temp_root))


@contextmanager
def workspace_from_github(url: str, branch: str = "") -> Iterator[RepoWorkspace]:
    owner, repo = parse_github_url(url)
    branch = (branch or "").strip()
    metadata = _repo_metadata(owner, repo)

    ref = branch or metadata.get("default_branch") or "HEAD"
    if any(part in {"..", ""} for part in ref.replace("\\", "/").split("/")):
        raise RepositoryError("Invalid branch name.")
    archive_url = (
        f"https://codeload.github.com/{owner}/{repo}/tar.gz/"
        f"{quote(ref, safe='/-._')}"
    )
    temp_dir = _new_temp()
    archive = temp_dir / "repository.tar.gz"
    extracted = temp_dir / "content"
    extracted.mkdir()

    downloaded = 0
    try:
        timeout = httpx.Timeout(settings.http_timeout, connect=10.0)
        with httpx.Client(timeout=timeout, follow_redirects=True,
                          headers=_github_headers()) as client:
            with client.stream("GET", archive_url) as response:
                if response.status_code == 404:
                    raise RepositoryError(
                        "Repository or branch not found. Check the URL and branch."
                    )
                if response.status_code != 200:
                    raise RepositoryError(
                        f"GitHub returned HTTP {response.status_code} while downloading."
                    )
                declared = int(response.headers.get("content-length", "0") or 0)
                if declared and declared > settings.max_download_bytes:
                    raise RepositoryError("Repository download exceeds the size limit.")
                with archive.open("wb") as handle:
                    for chunk in response.iter_bytes(64 * 1024):
                        downloaded += len(chunk)
                        if downloaded > settings.max_download_bytes:
                            raise RepositoryError("Repository download exceeds the size limit.")
                        handle.write(chunk)
        if downloaded == 0:
            raise RepositoryError("GitHub returned an empty archive.")

        _extract_tar(archive, extracted)
        if _count_files(extracted) == 0:
            raise RepositoryError("No analyzable files were found in this repository.")
        archive.unlink(missing_ok=True)

        info = RepoInfo(
            owner=owner,
            name=metadata.get("name") or repo,
            full_name=f"{owner}/{repo}",
            url=f"https://github.com/{owner}/{repo}",
            branch=ref if ref != "HEAD" else (metadata.get("default_branch") or ""),
            source="github",
            description=(metadata.get("description") or "")[:300],
            stars=int(metadata.get("stargazers_count") or 0),
            license=((metadata.get("license") or {}) or {}).get("spdx_id") or "",
            default_branch=metadata.get("default_branch") or "",
            size_kb=int(metadata.get("size") or 0),
        )
        yield RepoWorkspace(root=extracted, info=info, temporary=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


@contextmanager
def workspace_from_zip_bytes(data: bytes, filename: str = "upload.zip") -> Iterator[RepoWorkspace]:
    if len(data) > settings.max_upload_bytes:
        raise RepositoryError("Upload exceeds the size limit.")
    if len(data) < 4 or not data.startswith(b"PK"):
        raise RepositoryError("Upload a valid .zip archive.")

    temp_dir = _new_temp()
    archive = temp_dir / "upload.zip"
    extracted = temp_dir / "content"
    extracted.mkdir()
    try:
        archive.write_bytes(data)
        _extract_zip(archive, extracted)
        if _count_files(extracted) == 0:
            raise RepositoryError("The archive did not contain any analyzable files.")
        archive.unlink(missing_ok=True)
        name = Path(filename or "uploaded-repository").stem or "uploaded-repository"
        info = RepoInfo(name=name[:80], full_name=name[:80], source="upload")
        yield RepoWorkspace(root=extracted, info=info, temporary=True)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def clone_for_analysis(url: str, branch: str = "") -> tuple[io.BytesIO, str]:
    """Not used by the API. Kept out on purpose: repositories are never git-cloned
    so hooks, submodules and Git configuration cannot run."""
    raise NotImplementedError("Repositories are downloaded as archives, never cloned.")
