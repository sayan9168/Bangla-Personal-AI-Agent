"""SQLite storage shared by every part of the agent."""
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, List, Optional

from config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT,
    language TEXT,              -- NULL = detect automatically
    timezone TEXT,              -- NULL = settings.timezone
    session_id INTEGER,
    is_owner INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    last_seen INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    archived INTEGER NOT NULL DEFAULT 0,  -- 1 = covered by the session summary
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_session ON messages(session_id, archived, id);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    session_id INTEGER,         -- set for archived conversation only
    kind TEXT NOT NULL,         -- 'fact' | 'chat'
    content TEXT NOT NULL,
    embedder TEXT NOT NULL,
    vector BLOB NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS memories_user ON memories(user_id);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    kind TEXT NOT NULL,         -- 'reminder' sends text, 'task' runs text as a prompt
    text TEXT NOT NULL,
    cron TEXT,                  -- NULL = one-off
    next_run INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',  -- active | done | failed | cancelled
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_due ON jobs(status, next_run);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    starts_at INTEGER NOT NULL,
    ends_at INTEGER,
    location TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    job_id INTEGER              -- reminder that belongs to this event
);
CREATE INDEX IF NOT EXISTS events_user ON events(user_id, starts_at);
-- Every address a user writes from. Linked addresses share one user_id.
CREATE TABLE IF NOT EXISTS channels (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    last_used INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS todos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    text TEXT NOT NULL,
    done_at INTEGER,            -- NULL = open
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS todos_user ON todos(user_id, done_at);
CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    amount INTEGER NOT NULL,    -- in 1/100 of the currency
    category TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    day TEXT NOT NULL,          -- YYYY-MM-DD, the user's local date
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS expenses_user ON expenses(user_id, day);
"""

# Changes to tables that already exist in someone's database. Append only.
MIGRATIONS = [
    "ALTER TABLE jobs ADD COLUMN last_sent INTEGER",
]

# Tables whose rows move when two addresses are linked.
USER_TABLES = ("sessions", "memories", "jobs", "events", "todos", "expenses")

_lock = threading.RLock()
_conn: Optional[sqlite3.Connection] = None


def now() -> int:
    return int(time.time())


def data_dir() -> Path:
    path = Path(settings.data_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _connection() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        conn = sqlite3.connect(data_dir() / "agent.db", check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)
        done = conn.execute("PRAGMA user_version").fetchone()[0]
        for version, statement in enumerate(MIGRATIONS[done:], start=done + 1):
            with conn:
                conn.execute("BEGIN")
                conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {version}")
        _conn = conn
    return _conn


@contextmanager
def transaction():
    """Run several statements atomically. Nested use joins the outer transaction."""
    with _lock:
        conn = _connection()
        if conn.in_transaction:
            yield conn
            return
        with conn:
            conn.execute("BEGIN")
            yield conn


def execute(sql: str, *params: Any) -> sqlite3.Cursor:
    with transaction() as conn:
        return conn.execute(sql, params)


def query(sql: str, *params: Any) -> List[sqlite3.Row]:
    with _lock:
        return _connection().execute(sql, params).fetchall()


def query_one(sql: str, *params: Any) -> Optional[sqlite3.Row]:
    with _lock:
        return _connection().execute(sql, params).fetchone()


def close() -> None:
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None
