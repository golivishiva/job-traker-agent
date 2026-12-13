"""SQLite storage. SQLite = a whole database inside one file (data/tracker.db)."""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .models import STATUSES, JobDetails

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    company         TEXT NOT NULL,
    role            TEXT NOT NULL,
    location        TEXT,
    job_type        TEXT,
    stipend         TEXT,
    deadline        TEXT,
    skills          TEXT NOT NULL DEFAULT '[]',
    recruiter_email TEXT,
    status          TEXT NOT NULL DEFAULT 'Saved',
    match_score     INTEGER NOT NULL DEFAULT 0,
    email_subject   TEXT,
    email_body      TEXT,
    notes           TEXT NOT NULL DEFAULT '',
    source_text     TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
"""

EXPORT_COLUMNS = ["id", "company", "role", "job_type", "location", "stipend", "deadline",
                  "skills", "recruiter_email", "status", "match_score", "notes",
                  "created_at", "updated_at"]


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def _row(row: sqlite3.Row) -> Dict:
        d = dict(row)
        try:
            d["skills"] = json.loads(d.get("skills") or "[]")
        except json.JSONDecodeError:
            d["skills"] = []
        return d

    # ---- create -------------------------------------------------------
    def add_application(self, job: JobDetails, source_text: str = "", match_score: int = 0,
                        email_subject: str = "", email_body: str = "",
                        status: str = "Saved") -> int:
        now = _now()
        with self._conn() as c:
            cur = c.execute(
                """INSERT INTO applications (company, role, location, job_type, stipend, deadline,
                   skills, recruiter_email, status, match_score, email_subject, email_body,
                   source_text, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (job.company, job.role, job.location, job.job_type, job.stipend, job.deadline,
                 json.dumps(job.skills), job.recruiter_email, status, match_score,
                 email_subject, email_body, source_text, now, now))
            return int(cur.lastrowid)

    # ---- read ---------------------------------------------------------
    def all(self, status: Optional[str] = None) -> List[Dict]:
        sql, args = "SELECT * FROM applications", ()
        if status and status != "All":
            sql += " WHERE status = ?"
            args = (status,)
        sql += " ORDER BY id DESC"
        with self._conn() as c:
            return [self._row(r) for r in c.execute(sql, args).fetchall()]

    def get(self, app_id: int) -> Optional[Dict]:
        with self._conn() as c:
            r = c.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
            return self._row(r) if r else None

    def stats(self) -> Dict[str, int]:
        counts = {s: 0 for s in STATUSES}
        with self._conn() as c:
            for r in c.execute("SELECT status, COUNT(*) n FROM applications GROUP BY status"):
                counts[r["status"]] = r["n"]
        counts["Total"] = sum(counts[s] for s in STATUSES if s in counts)
        return counts

    # ---- update / delete ---------------------------------------------
    def _update(self, app_id: int, **fields) -> None:
        fields["updated_at"] = _now()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._conn() as c:
            c.execute(f"UPDATE applications SET {cols} WHERE id = ?", (*fields.values(), app_id))

    def update_status(self, app_id: int, status: str) -> None:
        if status not in STATUSES:
            raise ValueError(f"Invalid status: {status}")
        self._update(app_id, status=status)

    def update_notes(self, app_id: int, notes: str) -> None:
        self._update(app_id, notes=notes)

    def update_email(self, app_id: int, subject: str, body: str) -> None:
        self._update(app_id, email_subject=subject, email_body=body)

    def delete(self, app_id: int) -> None:
        with self._conn() as c:
            c.execute("DELETE FROM applications WHERE id = ?", (app_id,))

    # ---- export -------------------------------------------------------
    def export_csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(EXPORT_COLUMNS)
        for r in self.all():
            row = []
            for col in EXPORT_COLUMNS:
                v = r.get(col)
                row.append(", ".join(v) if isinstance(v, list) else ("" if v is None else v))
            w.writerow(row)
        return buf.getvalue()
