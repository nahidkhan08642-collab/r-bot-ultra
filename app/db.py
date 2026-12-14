"""SQLite storage (stdlib only). Single shared connection guarded by a lock."""
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conv_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'message',
    content TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conv_id, id);
CREATE TABLE IF NOT EXISTS memories(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    text TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS models(
    model_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    name TEXT,
    task TEXT,
    license TEXT,
    downloads INTEGER DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'catalog_only',
    source TEXT NOT NULL,
    meta TEXT,
    updated REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_models_task ON models(task);
CREATE INDEX IF NOT EXISTS idx_models_status ON models(status);
CREATE TABLE IF NOT EXISTS approvals(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conv_id INTEGER NOT NULL,
    tool TEXT NOT NULL,
    args TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    prompt TEXT NOT NULL,
    every_minutes INTEGER NOT NULL,
    last_run REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS workflows(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    graph TEXT NOT NULL,
    updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS bots(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    model TEXT NOT NULL DEFAULT 'auto',
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pages(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    html TEXT NOT NULL,
    created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    action TEXT NOT NULL,
    detail TEXT
);
"""


class Database:
    def __init__(self, path):
        path = str(path)
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.RLock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            if "bot_id" not in [r[1] for r in self._conn.execute("PRAGMA table_info(conversations)")]:
                self._conn.execute("ALTER TABLE conversations ADD COLUMN bot_id INTEGER")  # old databases
            self._conn.commit()

    def execute(self, sql, params=()):
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur.lastrowid

    def executemany(self, sql, rows):
        with self._lock:
            self._conn.executemany(sql, rows)
            self._conn.commit()

    def query(self, sql, params=()):
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # --- helpers -----------------------------------------------------
    def audit(self, action, detail=""):
        self.execute(
            "INSERT INTO audit(ts, action, detail) VALUES(?,?,?)",
            (time.time(), action, str(detail)[:500]),
        )

    def new_conversation(self, title, bot_id=None):
        return self.execute(
            "INSERT INTO conversations(title, created, bot_id) VALUES(?,?,?)",
            (title[:80] or "New chat", time.time(), bot_id),
        )

    def add_message(self, conv_id, role, content, kind="message"):
        return self.execute(
            "INSERT INTO messages(conv_id, role, kind, content, created) VALUES(?,?,?,?,?)",
            (conv_id, role, kind, content, time.time()),
        )

    def messages(self, conv_id, limit=500):
        rows = self.query(
            "SELECT id, role, kind, content, created FROM messages "
            "WHERE conv_id=? ORDER BY id DESC LIMIT ?",
            (conv_id, limit),
        )
        rows.reverse()
        return rows

    def delete_conversation(self, conv_id):
        self.execute("DELETE FROM approvals WHERE conv_id=?", (conv_id,))
        self.execute("DELETE FROM conversations WHERE id=?", (conv_id,))
