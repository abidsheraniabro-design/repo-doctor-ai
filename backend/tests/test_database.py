from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from repo_doctor.database import (cleanup_expired, get_scan, init_db,
                                  latest_for_repo, new_scan_id, save_scan)


def _report(scan_id: str) -> dict:
    return {
        "id": scan_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "repo": {"full_name": "acme/api", "branch": "main", "source": "github"},
        "overall": 72,
        "grade": "C",
    }


def test_report_roundtrip_and_latest(tmp_path):
    db = tmp_path / "reports.db"
    init_db(db)
    scan_id = new_scan_id()
    save_scan(_report(scan_id), path=db)
    assert get_scan(scan_id, path=db)["overall"] == 72
    assert latest_for_repo("acme/api", path=db)["id"] == scan_id
    assert get_scan("missing", path=db) is None


def test_expired_report_is_not_returned_or_listed(tmp_path):
    db = tmp_path / "reports.db"
    init_db(db)
    scan_id = new_scan_id()
    save_scan(_report(scan_id), path=db)
    expired = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    with sqlite3.connect(db) as connection:
        connection.execute("UPDATE scans SET expires_at = ? WHERE id = ?", (expired, scan_id))
        connection.commit()
    assert get_scan(scan_id, path=db) is None
    assert latest_for_repo("acme/api", path=db) is None
    assert cleanup_expired(path=db) == 1
    assert get_scan(scan_id, path=db) is None
