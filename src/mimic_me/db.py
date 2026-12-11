"""SQLite store of my prompts: the full history, soft deletes and processing marks."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS prompts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    text         TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    removed_at   TEXT,
    processed_at TEXT
);
CREATE INDEX IF NOT EXISTS prompts_pending ON prompts (processed_at, removed_at);
"""


@dataclass(frozen=True)
class Prompt:
    id: int
    text: str
    created_at: str


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn


def add_prompt(conn: sqlite3.Connection, text: str) -> int:
    with conn:
        cur = conn.execute("INSERT INTO prompts (text, created_at) VALUES (?, ?)", (text, now()))
    assert cur.lastrowid is not None
    return cur.lastrowid


def count_pending(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM prompts WHERE processed_at IS NULL AND removed_at IS NULL").fetchone()
    return int(row[0])


def pending(conn: sqlite3.Connection, limit: int) -> list[Prompt]:
    rows = conn.execute(
        "SELECT id, text, created_at FROM prompts"
        " WHERE processed_at IS NULL AND removed_at IS NULL ORDER BY id LIMIT ?",
        (limit,),
    ).fetchall()
    return [Prompt(id=r[0], text=r[1], created_at=r[2]) for r in rows]


def mark_processed(conn: sqlite3.Connection, ids: Sequence[int]) -> None:
    stamp = now()
    with conn:
        conn.executemany("UPDATE prompts SET processed_at = ? WHERE id = ?", [(stamp, i) for i in ids])


def reset_processed(conn: sqlite3.Connection) -> None:
    with conn:
        conn.execute("UPDATE prompts SET processed_at = NULL")
