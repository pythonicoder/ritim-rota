"""SQLite: external API cache and shareable walks."""

import json
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS walks (
    id TEXT PRIMARY KEY, plan TEXT NOT NULL, created_at REAL NOT NULL
);
"""


class Storage:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            db.execute("DELETE FROM cache WHERE expires_at < ?", (time.time(),))

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def cache_get(self, key: str) -> Any | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT value FROM cache WHERE key = ? AND expires_at > ?", (key, time.time())
            ).fetchone()
        return json.loads(row[0]) if row else None

    def cache_set(self, key: str, value: Any, ttl: float) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO cache VALUES (?, ?, ?)",
                (key, json.dumps(value), time.time() + ttl),
            )

    def save_walk(self, walk_id: str, plan_json: str) -> None:
        with self._connect() as db:
            db.execute("INSERT INTO walks VALUES (?, ?, ?)", (walk_id, plan_json, time.time()))

    def load_walk(self, walk_id: str) -> str | None:
        with self._connect() as db:
            row = db.execute("SELECT plan FROM walks WHERE id = ?", (walk_id,)).fetchone()
        return row[0] if row else None
