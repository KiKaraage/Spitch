"""Saved scores, kept on this device in a small SQLite database.

Every attempt is stored, with the round, language and level it belonged to, so
progress and unlocks can be derived later. While running from source the
database lives in the project's local folder; inside the Flatpak it follows XDG.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from paths import in_source_checkout
from sentences import DEFAULT_LANGUAGE, round_settings


def data_dir() -> Path:
    override = os.environ.get("SPITCH_DATA_DIR")
    if override:
        return Path(override)
    if in_source_checkout():
        # Playground ignores its local folder. Keeping the dev database here
        # means saving a score does not trigger a hot restart of the preview.
        project = Path(__file__).resolve().parent.parent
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
            model TEXT NOT NULL,
            round_id TEXT,
            language TEXT,
            level TEXT
        )"""
    )
    # A database written before rounds existed needs the three new columns.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(scores)")}
    for name in ("round_id", "language", "level"):
        if name not in columns:
            conn.execute(f"ALTER TABLE scores ADD COLUMN {name} TEXT")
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


def add_score(
    score: int,
    phrase: str,
    heard: str,
    length: str,
    model: str,
    *,
    language: str = DEFAULT_LANGUAGE,
    level: str | None = None,
    round_id: str | None = None,
) -> list[dict]:
    """Save one attempt; the five old positional arguments still work."""
    with _connect() as conn:
        conn.execute(
            """INSERT INTO scores (ts, score, phrase, heard, length, model, language, level, round_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                score, phrase, heard, length, model, language, level or length, round_id,
            ),
        )
    return load_scores()


def add_attempt(round_id: str, language: str, level: str, score: int,
                phrase: str, heard: str, model: str) -> list[dict]:
    """Save an attempt made inside a numbered round."""
    return add_score(
        score, phrase, heard, level, model,
        language=language, level=level, round_id=round_id,
    )


def passing_levels(language: str = DEFAULT_LANGUAGE) -> set[str]:
    """Levels with at least one fully scored, passing round on record."""
    settings = round_settings(language)
    size, pass_score = settings["size"], settings["pass_score"]
    with _connect() as conn:
        rows = conn.execute(
            "SELECT language, level, score, round_id FROM scores WHERE round_id IS NOT NULL"
        ).fetchall()
    rounds: dict[str, list] = {}
    for row in rows:
        if row["language"] == language:
            rounds.setdefault(row["round_id"], []).append(row)
    passed = set()
    for attempts in rounds.values():
        if len(attempts) < size:
            continue
        if sum(item["score"] for item in attempts) / len(attempts) >= pass_score:
            passed.add(attempts[-1]["level"])
    return passed


def clear_scores() -> list[dict]:
    with _connect() as conn:
        conn.execute("DELETE FROM scores")
    return []


def best_score(scores: list[dict]) -> int:
    return max((int(s.get("score", 0)) for s in scores), default=0)


def _date_of(item: dict) -> date | None:
    try:
        return datetime.fromisoformat(item["ts"]).date()
    except (KeyError, TypeError, ValueError):
        return None


def best_by_level(scores: list[dict] | None = None) -> dict[str, int]:
    """The best clarity score reached at each level, old rows included."""
    items = load_scores() if scores is None else scores
    bests: dict[str, int] = {}
    for item in items:
        level = item.get("level") or item.get("length") or "basic"
        score = int(item.get("score", 0))
        bests[level] = max(bests.get(level, 0), score)
    return bests


def streak_days(scores: list[dict] | None = None) -> int:
    """Consecutive practice days ending today, or yesterday before today's play."""
    items = load_scores() if scores is None else scores
    days = {value for value in (_date_of(item) for item in items) if value is not None}
    today = date.today()
    cursor = today if today in days else today - timedelta(days=1)
    if cursor not in days:
        return 0
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def weekly_average(scores: list[dict] | None = None, days: int = 7) -> int:
    """Average clarity over the last `days` calendar days, or 0 with no play."""
    items = load_scores() if scores is None else scores
    today = date.today()
    start = today - timedelta(days=days - 1)
    values = []
    for item in items:
        when = _date_of(item)
        if when is not None and start <= when <= today:
            values.append(int(item.get("score", 0)))
    return round(sum(values) / len(values)) if values else 0
