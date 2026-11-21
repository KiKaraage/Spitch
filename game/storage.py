"""Saved scores, kept on this device in a small SQLite database.

The recipe asks for SQLite. While running from source the database lives in
`.spitch-data/` inside the project; inside the Flatpak it follows XDG data.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("SPITCH_DATA_DIR")
    if override:
        return Path(override)
    project = Path(__file__).resolve().parent.parent
    if (project / "src" / "main.py").exists():
        # Playground ignores its local folder. Keeping the dev database here
        # means saving a score does not trigger a hot restart of the preview.
        return project / ".playground" / "local" / "spitch-data"
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / "spitch"


def db_path() -> Path:
    return data_dir() / "scores.sqlite"


def _connect() -> sqlite3.Connection:
    data_dir().mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path()))
    conn.row_factory = sqlite3.Row
    conn.execute(
        """CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            score INTEGER NOT NULL,
            phrase TEXT NOT NULL,
            heard TEXT NOT NULL,
            length TEXT NOT NULL,
            model TEXT NOT NULL
        )"""
    )
    return conn


def load_scores(limit: int | None = None) -> list[dict]:
    with _connect() as conn:
        query = "SELECT * FROM scores ORDER BY id"
        params: tuple = ()
        if limit is not None:
            query += " DESC LIMIT ?"
            params = (limit,)
        rows = conn.execute(query, params).fetchall()
    items = [dict(row) for row in rows]
    if limit is not None:
        items.reverse()
    return items


def add_score(score: int, phrase: str, heard: str, length: str, model: str) -> list[dict]:
    with _connect() as conn:
        conn.execute(
            "INSERT INTO scores (ts, score, phrase, heard, length, model) VALUES (?, ?, ?, ?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(timespec="seconds"), score, phrase, heard, length, model),
        )
    return load_scores()


def clear_scores() -> list[dict]:
    with _connect() as conn:
        conn.execute("DELETE FROM scores")
    return []


def best_score(scores: list[dict]) -> int:
    return max((int(s.get("score", 0)) for s in scores), default=0)
