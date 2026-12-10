"""SQLite storage: tenders, analysis results and profile history."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database.db"


@contextmanager
def conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init() -> None:
    with conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS tenders (
            id TEXT PRIMARY KEY, filename TEXT, path TEXT, source TEXT, uploaded_at TEXT,
            status TEXT, error TEXT, analyzed_at TEXT, decision TEXT, result TEXT, meta TEXT);
        CREATE TABLE IF NOT EXISTS profile_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, saved_at TEXT, text TEXT, comment TEXT);
        CREATE TABLE IF NOT EXISTS activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, kind TEXT, tender_id TEXT, message TEXT);
        """)


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def log(kind: str, message: str, tender_id: str | None = None) -> None:
    with conn() as c:
        c.execute("INSERT INTO activity(at, kind, tender_id, message) VALUES (?,?,?,?)", (now(), kind, tender_id, message))


def upsert_tender(tid: str, filename: str, path: str, source: str) -> None:
    with conn() as c:
        c.execute("""INSERT INTO tenders(id, filename, path, source, uploaded_at, status) VALUES (?,?,?,?,?, 'uploaded')
                     ON CONFLICT(id) DO UPDATE SET filename=excluded.filename, path=excluded.path""",
                  (tid, filename, path, source, now()))


def save_result(tid: str, result: dict | None, meta: dict | None, error: str | None = None) -> None:
    with conn() as c:
        c.execute("UPDATE tenders SET status=?, error=?, analyzed_at=?, decision=?, result=?, meta=? WHERE id=?",
                  ("error" if error else "analyzed", error, now(), result["decision"] if result else None,
                   json.dumps(result, ensure_ascii=False) if result else None,
                   json.dumps(meta, ensure_ascii=False, default=str) if meta else None, tid))


def get(tid: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM tenders WHERE id=?", (tid,)).fetchone()
    return _row(r) if r else None


def all_tenders() -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT * FROM tenders ORDER BY uploaded_at DESC, id").fetchall()
    return [_row(r) for r in rows]


def _row(r) -> dict:
    d = dict(r)
    d["result"] = json.loads(d["result"]) if d.get("result") else None
    d["meta"] = json.loads(d["meta"]) if d.get("meta") else None
    return d


def add_profile_version(text: str, comment: str) -> None:
    with conn() as c:
        c.execute("INSERT INTO profile_history(saved_at, text, comment) VALUES (?,?,?)", (now(), text, comment))


def profile_history(limit: int = 50) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM profile_history ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]


def activity(limit: int = 20) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
