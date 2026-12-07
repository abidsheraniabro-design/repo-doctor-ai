"""SQLite persistence for shareable reports and badges."""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import settings

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    repo_full_name TEXT NOT NULL,
    branch TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    overall INTEGER NOT NULL,
    report_json TEXT NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scans_repo ON scans(repo_full_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_scans_expires ON scans(expires_at);
"""


def _connect(path: Path | None = None) -> sqlite3.Connection:
    target = path or settings.db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(target, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def init_db(path: Path | None = None) -> None:
    with _connect(path) as connection:
        connection.executescript(_SCHEMA)


init_db()


_ID_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def new_scan_id() -> str:
    token = secrets.token_urlsafe(9)
    # The ID is passed as a positional argument to the CLI, so it must not start
    # with "-" (argparse would read it as an option) or "_".
    if token[0] in "-_":
        token = secrets.choice(_ID_ALPHABET) + token[1:]
    return token


def save_scan(report: dict[str, Any], path: Path | None = None) -> str:
    scan_id = report["id"]
    created = report["created_at"]
    if isinstance(created, datetime):
        created = created.isoformat()
    repo = report.get("repo", {})
    expires = (datetime.now(timezone.utc) + timedelta(days=settings.scan_ttl_days)).isoformat()

    with _connect(path) as connection:
        connection.execute(
            "INSERT OR REPLACE INTO scans "
            "(id, created_at, repo_full_name, branch, source, overall, report_json, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                scan_id,
                created,
                repo.get("full_name", "unknown"),
                repo.get("branch", ""),
                repo.get("source", "upload"),
                int(report.get("overall", 0)),
                json.dumps(report, ensure_ascii=False),
                expires,
            ),
        )
        connection.commit()
    return scan_id


def get_scan(scan_id: str, path: Path | None = None) -> dict[str, Any] | None:
    if not scan_id or len(scan_id) > 64:
        return None
    with _connect(path) as connection:
        row = connection.execute(
            "SELECT report_json, expires_at FROM scans WHERE id = ?", (scan_id,)
        ).fetchone()
    if not row:
        return None
    try:
        expires = datetime.fromisoformat(row["expires_at"])
    except ValueError:
        return None
    if expires < datetime.now(timezone.utc):
        return None
    return json.loads(row["report_json"])


def latest_for_repo(full_name: str, path: Path | None = None) -> dict[str, Any] | None:
    with _connect(path) as connection:
        row = connection.execute(
            "SELECT report_json, expires_at FROM scans WHERE repo_full_name = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (full_name,),
        ).fetchone()
    if not row:
        return None
    try:
        expires = datetime.fromisoformat(row["expires_at"])
    except ValueError:
        return None
    if expires < datetime.now(timezone.utc):
        return None
    return json.loads(row["report_json"])


def cleanup_expired(path: Path | None = None) -> int:
    now = datetime.now(timezone.utc).isoformat()
    with _connect(path) as connection:
        cursor = connection.execute("DELETE FROM scans WHERE expires_at < ?", (now,))
        connection.commit()
        return cursor.rowcount
