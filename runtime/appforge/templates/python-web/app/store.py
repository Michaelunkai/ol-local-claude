"""SQLite storage for __APP_NAME__ (stdlib sqlite3 only).

The database file comes from the DATA_DB environment variable, read on every call, so tests and
the installed app can point it at different files. Each call opens and closes its own connection.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
)
"""


def db_path() -> Path:
    return Path(os.environ.get("DATA_DB") or Path.cwd() / "items.db")


def _connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    con = _connect()
    try:
        with con:
            con.execute(SCHEMA)
    finally:
        con.close()


def list_items() -> list[dict]:
    con = _connect()
    try:
        rows = con.execute("SELECT id, title, note, created_at FROM items ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def add_item(title: str, note: str = "") -> dict:
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con = _connect()
    try:
        with con:
            cur = con.execute("INSERT INTO items (title, note, created_at) VALUES (?, ?, ?)",
                              (title, note, created))
            new_id = cur.lastrowid
        return {"id": new_id, "title": title, "note": note, "created_at": created}
    finally:
        con.close()


def delete_item(item_id: int) -> bool:
    con = _connect()
    try:
        with con:
            cur = con.execute("DELETE FROM items WHERE id = ?", (item_id,))
            return cur.rowcount > 0
    finally:
        con.close()
