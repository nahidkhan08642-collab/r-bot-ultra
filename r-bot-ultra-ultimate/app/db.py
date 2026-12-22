import sqlite3
from datetime import datetime, timezone
from app.config import settings


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            channel TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            channel TEXT NOT NULL,
            sender TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            provider TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note TEXT NOT NULL,
            tag TEXT DEFAULT 'general',
            created_at TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS custom_bots (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            handle TEXT NOT NULL,
            role TEXT NOT NULL,
            color TEXT NOT NULL,
            system_prompt TEXT NOT NULL
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            agent_id TEXT NOT NULL,
            prompt TEXT NOT NULL,
            interval_min INTEGER DEFAULT 60,
            status TEXT DEFAULT 'ACTIVE',
            last_output TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    cur.execute(
        "INSERT OR IGNORE INTO sessions (id, title, channel, updated_at) VALUES (?, ?, ?, ?)",
        ("default-crew", "Crew Command Room", "group", now),
    )
    conn.commit()
    conn.close()


def list_sessions() -> list[dict]:
    conn = get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM sessions ORDER BY updated_at DESC").fetchall()]
    conn.close()
    return rows


def create_session(session_id: str, title: str, channel: str) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO sessions (id, title, channel, updated_at) VALUES (?, ?, ?, ?)",
        (session_id, title, channel, now),
    )
    conn.commit()
    conn.close()
    return {"id": session_id, "title": title, "channel": channel, "updated_at": now}


def save_message(session_id: str, channel: str, sender: str, role: str, content: str, provider: str = "") -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO messages (session_id, channel, sender, role, content, provider, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (session_id, channel, sender, role, content, provider, now),
    )
    msg_id = cur.lastrowid
    conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
    conn.commit()
    conn.close()
    return {
        "id": msg_id,
        "session_id": session_id,
        "channel": channel,
        "sender": sender,
        "role": role,
        "content": content,
        "provider": provider,
        "created_at": now,
    }


def get_messages(session_id: str, limit: int = 80) -> list[dict]:
    conn = get_conn()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    ][::-1]
    conn.close()
    return rows


def clear_messages(session_id: str) -> None:
    conn = get_conn()
    conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
    conn.commit()
    conn.close()


def add_memory(note: str, tag: str = "general") -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("INSERT INTO memories (note, tag, created_at) VALUES (?, ?, ?)", (note, tag, now))
    mem_id = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": mem_id, "note": note, "tag": tag, "created_at": now}


def list_memories(limit: int = 40) -> list[dict]:
    conn = get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM memories ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
    conn.close()
    return rows


def delete_memory(mem_id: int) -> None:
    conn = get_conn()
    conn.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
    conn.commit()
    conn.close()


def list_custom_bots() -> list[dict]:
    conn = get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM custom_bots").fetchall()]
    conn.close()
    return rows


def save_custom_bot(bot_id: str, name: str, handle: str, role: str, color: str, system_prompt: str) -> dict:
    conn = get_conn()
    conn.execute(
        "INSERT OR REPLACE INTO custom_bots (id, name, handle, role, color, system_prompt) VALUES (?, ?, ?, ?, ?, ?)",
        (bot_id, name, handle, role, color, system_prompt),
    )
    conn.commit()
    conn.close()
    return {"id": bot_id, "name": name, "handle": handle, "role": role, "color": color, "system_prompt": system_prompt}


def create_job(title: str, agent_id: str, prompt: str, interval_min: int = 60) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO jobs (title, agent_id, prompt, interval_min, status, last_output, created_at) VALUES (?, ?, ?, ?, 'ACTIVE', '', ?)",
        (title, agent_id, prompt, interval_min, now),
    )
    jid = cur.lastrowid
    conn.commit()
    conn.close()
    return {"id": jid, "title": title, "agent_id": agent_id, "prompt": prompt, "interval_min": interval_min, "status": "ACTIVE", "last_output": "", "created_at": now}


def list_jobs() -> list[dict]:
    conn = get_conn()
    rows = [dict(r) for r in conn.execute("SELECT * FROM jobs ORDER BY id DESC").fetchall()]
    conn.close()
    return rows


def update_job_output(job_id: int, output: str) -> None:
    conn = get_conn()
    conn.execute("UPDATE jobs SET last_output = ? WHERE id = ?", (output, job_id))
    conn.commit()
    conn.close()
