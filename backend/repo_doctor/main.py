"""FastAPI application for Repo Doctor AI.

The analysis core never depends on FastAPI or Pydantic, so it can also run in a
CLI or from a constrained environment. This module is the production API layer.
"""

from __future__ import annotations

import asyncio
import io
import re
import threading
import time
import zipfile
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import __version__
from .ai_engine import ai_status, explain_issue, fixes_to_patch, generate_fixes
from .config import settings
from .database import cleanup_expired, get_scan, latest_for_repo, save_scan
from .github_integration import (create_issue, github_status, issue_draft,
                                 pr_draft)
from .models import jsonable
from .orchestrator import scan_github, scan_path, scan_self, scan_zip
from .report_generator import (badge_markdown, badge_svg, download_name,
                               html_report, markdown_report)
from .repository_manager import RepositoryError
from .schemas import (ConfigResponse, ExplainRequest, FixRequest,
                      GitHubIssueRequest, ScanUrlRequest)

SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
_SCAN_SLOTS = asyncio.Semaphore(settings.max_concurrent_scans)
_RATE_LOCK = threading.Lock()
_RATE: dict[str, list[float]] = {}
RATE_LIMIT_PER_MINUTE = 30


class RateLimitError(RuntimeError):
    pass


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings.ensure_dirs()
    cleanup_expired()
    yield


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Real static repository health analysis with optional AI-assisted fixes.",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
    expose_headers=["Content-Disposition", "X-RateLimit-Remaining"],
)


@app.middleware("http")
async def security_and_rate_limit(request: Request, call_next):
    started = time.monotonic()
    if request.url.path.startswith("/api/"):
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with _RATE_LOCK:
            history = [item for item in _RATE.get(client, []) if now - item < 60]
            if len(history) >= RATE_LIMIT_PER_MINUTE:
                _RATE[client] = history
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many scan requests. Wait a minute and retry."},
                    headers={"Retry-After": "60"},
                )
            history.append(now)
            _RATE[client] = history
            remaining = max(0, RATE_LIMIT_PER_MINUTE - len(history))
    else:
        remaining = RATE_LIMIT_PER_MINUTE
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    response.headers["X-Response-Time"] = f"{(time.monotonic() - started) * 1000:.0f}ms"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def origin_for(request: Request) -> str:
    return settings.public_base_url or str(request.base_url).rstrip("/")


def _check_id(scan_id: str) -> str:
    if not SAFE_ID.fullmatch(scan_id or ""):
        raise HTTPException(status_code=400, detail="Invalid report id.")
    return scan_id


def _stored(scan_id: str) -> dict[str, Any]:
    report = get_scan(_check_id(scan_id))
    if not report:
        raise HTTPException(status_code=404, detail="Report not found or expired.")
    return report


def _safe_failure(exc: Exception) -> HTTPException:
    if isinstance(exc, RepositoryError):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, PermissionError):
        return HTTPException(status_code=403, detail=str(exc))
    return HTTPException(
        status_code=502,
        detail="The scan could not complete. Check the repository URL and try again.",
    )


async def _run_scan(converter) -> dict[str, Any]:
    async with _SCAN_SLOTS:
        try:
            report = await run_in_threadpool(converter)
        except Exception as exc:
            raise _safe_failure(exc) from exc
    payload = jsonable(report)
    try:
        save_scan(payload)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="The scan finished but the report could not be stored.",
        ) from exc
    return payload


def _attachment(name: str) -> dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{name}"'}


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "name": settings.app_name,
        "version": __version__,
        "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


@app.get("/api/config", response_model=ConfigResponse)
async def config() -> dict[str, Any]:
    return {
        "name": settings.app_name,
        "version": __version__,
        "ai": ai_status(),
        "limits": {
            "max_upload_mb": round(settings.max_upload_bytes / 1024 / 1024),
            "max_files": settings.max_files,
            "max_scan_seconds": settings.max_scan_seconds,
            "report_ttl_days": settings.scan_ttl_days,
            "max_concurrent_scans": settings.max_concurrent_scans,
        },
        "github_write_enabled": settings.github_write_enabled,
        "github": github_status(),
        "supported_sources": ["github", "upload"],
    }


@app.post("/api/scan/url")
async def scan_url(payload: ScanUrlRequest) -> dict[str, Any]:
    return await _run_scan(lambda: scan_github(payload.url, payload.branch))


@app.post("/api/scan/upload")
async def scan_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Upload a .zip archive of the repository.")
    data = bytearray()
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"Upload exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
            )
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded archive is empty.")
    if not zipfile.is_zipfile(io.BytesIO(bytes(data))):
        raise HTTPException(status_code=400, detail="Upload a valid .zip archive.")
    return await _run_scan(lambda: scan_zip(bytes(data), file.filename or "upload.zip"))


@app.post("/api/scan/self")
async def scan_project() -> dict[str, Any]:
    if not settings.allow_self_scan:
        raise HTTPException(status_code=403, detail="Self-scan is disabled on this server.")
    return await _run_scan(scan_self)


@app.get("/api/scans/{scan_id}")
async def scan_report(scan_id: str) -> dict[str, Any]:
    return _stored(scan_id)


@app.get("/api/scans/{scan_id}/markdown")
async def scan_markdown(scan_id: str, request: Request) -> Response:
    report = _stored(scan_id)
    return Response(
        markdown_report(report, origin_for(request)),
        media_type="text/markdown; charset=utf-8",
        headers=_attachment(download_name(report, "md")),
    )


@app.get("/api/scans/{scan_id}/html")
async def scan_html(scan_id: str, request: Request) -> HTMLResponse:
    report = _stored(scan_id)
    return HTMLResponse(html_report(report, origin_for(request)))


@app.get("/api/scans/{scan_id}/badge.svg")
async def scan_badge(scan_id: str) -> Response:
    report = _stored(scan_id)
    return Response(
        badge_svg(int(report.get("overall", 0))),
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/api/scans/{scan_id}/readme")
async def scan_readme(scan_id: str) -> Response:
    report = _stored(scan_id)
    markdown = (report.get("readme") or {}).get("markdown") or ""
    if not markdown:
        raise HTTPException(status_code=404, detail="No README draft was generated.")
    return Response(markdown, media_type="text/markdown; charset=utf-8")


@app.post("/api/scans/{scan_id}/fixes")
async def scan_fixes(scan_id: str, payload: FixRequest) -> dict[str, Any]:
    report = _stored(scan_id)
    return jsonable(generate_fixes(report, consent=payload.consent))


@app.get("/api/scans/{scan_id}/patch")
async def scan_patch(scan_id: str) -> Response:
    report = _stored(scan_id)
    fixes = generate_fixes(report, consent=False)
    patch = fixes_to_patch(fixes.fixes)
    if not patch:
        raise HTTPException(status_code=404, detail="No applicable patch was generated.")
    return Response(
        patch,
        media_type="text/x-patch; charset=utf-8",
        headers=_attachment(download_name(report, "patch")),
    )


@app.post("/api/scans/{scan_id}/explain")
async def scan_explain(scan_id: str, payload: ExplainRequest) -> dict[str, Any]:
    report = _stored(scan_id)
    issue = next((item for item in report.get("issues") or []
                  if item.get("id") == payload.issue_id), None)
    if not issue:
        raise HTTPException(status_code=404, detail="Finding not found in this report.")
    return {"issue_id": payload.issue_id, "explanation": explain_issue(issue), "used_ai": False}


@app.get("/api/scans/{scan_id}/github/issue")
async def github_issue_draft(scan_id: str, request: Request) -> dict[str, Any]:
    report = _stored(scan_id)
    try:
        draft = issue_draft(report, origin_for(request))
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return jsonable(draft) | {"write_enabled": settings.github_write_enabled}


@app.post("/api/scans/{scan_id}/github/issue")
async def github_issue_create(scan_id: str, payload: GitHubIssueRequest,
                              request: Request) -> dict[str, Any]:
    report = _stored(scan_id)
    try:
        return create_issue(report, confirm=payload.confirm, origin=origin_for(request))
    except (RepositoryError, PermissionError, RuntimeError) as exc:
        code = 403 if isinstance(exc, PermissionError) else 400
        raise HTTPException(status_code=code, detail=str(exc)) from exc


@app.get("/api/scans/{scan_id}/github/pr-draft")
async def github_pr_draft(scan_id: str, request: Request) -> dict[str, Any]:
    report = _stored(scan_id)
    try:
        fixes = generate_fixes(report, consent=False)
        return jsonable(pr_draft(report, jsonable(fixes)["fixes"], origin_for(request)))
    except RepositoryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/latest")
async def latest(full_name: str) -> dict[str, Any]:
    report = latest_for_repo(full_name)
    if not report:
        raise HTTPException(status_code=404, detail="No current report for that repository.")
    return report


@app.get("/api/scans/{scan_id}/badge")
async def badge_markdown_for(scan_id: str, request: Request) -> dict[str, str]:
    report = _stored(scan_id)
    origin = origin_for(request)
    return {
        "markdown": badge_markdown(report, origin),
        "url": f"{origin}/api/scans/{scan_id}/badge.svg",
        "report_url": f"{origin}/report/{scan_id}",
    }


# Serve the built React dashboard when it exists. The API remains usable alone.
_DIST = settings.frontend_dist
if _DIST.is_dir() and (_DIST / "index.html").is_file():
    assets = _DIST / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(_DIST / "index.html")

    @app.get("/report/{scan_id}")
    async def spa_report(scan_id: str) -> FileResponse:
        _check_id(scan_id)
        return FileResponse(_DIST / "index.html")

    @app.get("/favicon.svg")
    async def favicon() -> FileResponse:
        return FileResponse(_DIST / "favicon.svg")
else:
    @app.get("/")
    async def api_index() -> HTMLResponse:
        return HTMLResponse(
            "<h1>Repo Doctor AI API</h1>"
            "<p>Build the frontend with <code>pnpm build</code>, or use "
            "<a href='/api/docs'>/api/docs</a>.</p>"
        )


@app.get("/report/{scan_id}/raw")
async def raw_report(scan_id: str, request: Request) -> HTMLResponse:
    """Shareable server-rendered report, available even without the SPA build."""
    return HTMLResponse(html_report(_stored(scan_id), origin_for(request)))


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("repo_doctor.main:app", host="127.0.0.1", port=8000)
