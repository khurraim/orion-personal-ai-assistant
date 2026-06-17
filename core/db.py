"""SQLite persistence: conversation log + tool-run history.

A single connection is shared across threads (check_same_thread=False) and
guarded by a lock, which is plenty for a single-user assistant.
"""
import json
import sqlite3
import threading
import time

from config import DB_PATH

_lock = threading.Lock()
_conn: "sqlite3.Connection | None" = None


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
    return _conn


def init_db() -> None:
    conn = get_conn()
    with _lock:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                ts      REAL    NOT NULL,
                role    TEXT    NOT NULL,      -- 'user' | 'orion'
                source  TEXT    NOT NULL DEFAULT 'voice',
                content TEXT    NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tool_runs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                ts          REAL    NOT NULL,
                tool        TEXT    NOT NULL,
                args        TEXT    NOT NULL,  -- JSON
                result      TEXT    NOT NULL,
                duration_ms INTEGER NOT NULL,
                success     INTEGER NOT NULL
            );
            """
        )
        conn.commit()


def log_message(role: str, content: str, source: str = "voice") -> None:
    conn = get_conn()
    with _lock:
        conn.execute(
            "INSERT INTO messages (ts, role, source, content) VALUES (?, ?, ?, ?)",
            (time.time(), role, source, content),
        )
        conn.commit()


def log_tool_run(tool: str, args: dict, result: str, duration_ms: int, success: bool) -> None:
    conn = get_conn()
    with _lock:
        conn.execute(
            "INSERT INTO tool_runs (ts, tool, args, result, duration_ms, success) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (time.time(), tool, json.dumps(args), result, duration_ms, int(success)),
        )
        conn.commit()


def recent_messages(limit: int = 30) -> list:
    conn = get_conn()
    with _lock:
        rows = conn.execute(
            "SELECT ts, role, source, content FROM messages ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def recent_tool_runs(limit: int = 20) -> list:
    conn = get_conn()
    with _lock:
        rows = conn.execute(
            "SELECT ts, tool, args, result, duration_ms, success "
            "FROM tool_runs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for r in reversed(rows):
        d = dict(r)
        try:
            d["args"] = json.loads(d["args"])
        except (ValueError, TypeError):
            d["args"] = {}
        out.append(d)
    return out
