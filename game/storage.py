"""Saved scores — round-based, sum-scored (0-500), mode-aware.

Every attempt is stored inside a round (round_id). A round groups 5 sentences.
Records shows per-round rows: Mode (Echo/Mismatch/Translate), Languages (A or
A→B), Level (Level 1..N), Total. Sentence text is stored but hidden in UI.

Rotation: seen_phrases per language+level avoids repeats until full rotation.
Retry: only the last attempt per sentence index per round counts — we replace
the previous DB row for same (round_id, phrase) instead of appending.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

from paths import in_source_checkout
from sentences import DEFAULT_LANGUAGE, round_settings, LEVEL_IDS

# Old level ids → new canonical ones (keep backward compatible)
OLD_LEVEL_MAP = {
    "simple": "level-1",
    "basic": "level-1",
    "everyday": "level-2",
    "careful": "level-3",
    "long": "level-3",
    "formal": "level-4",
    "paragraph": "level-4",
    "advanced": "level-5",
}

def canonical_level(level: str | None) -> str:
    if not level:
        return LEVEL_IDS[0]
    lvl = level.strip().lower()
    lvl = OLD_LEVEL_MAP.get(lvl, lvl)
    if lvl in LEVEL_IDS:
        return lvl
    # numeric shortcuts: "1" → level-1
    if lvl in tuple(str(i) for i in range(1, len(LEVEL_IDS) + 1)):
        return f"level-{lvl}"
    # "level1" / "level 1"
    cleaned = lvl.replace(" ", "-")
    if cleaned.startswith("level-") and cleaned[3:].lstrip("-").isdigit():
        num = cleaned[3:].lstrip("-")
        return f"level-{num}"
    return lvl if lvl in LEVEL_IDS else LEVEL_IDS[0]


def display_level_label(code: str, level_id: str) -> str:
    """Try localized label, fallback to Level N."""
    try:
        from sentences import level_label as _ll
        lab = _ll(code, canonical_level(level_id))
        # If label is already Level 1 style, use it
        if lab != canonical_level(level_id):
            return lab
    except Exception:
        pass
    canon = canonical_level(level_id)
    if canon.startswith("level-"):
        try:
            n = int(canon.split("-")[1])
            return f"Level {n}"
        except Exception:
            pass
    return canon


def data_dir() -> Path:
    override = os.environ.get("SPITCH_DATA_DIR")
    if override:
        return Path(override)
    if in_source_checkout():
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
            language_b TEXT,
            level TEXT,
            mode TEXT
        )"""
    )
    columns = {row[1] for row in conn.execute("PRAGMA table_info(scores)")}
    for name in ("round_id", "language", "level", "mode", "language_b"):
        if name not in columns:
            conn.execute(f"ALTER TABLE scores ADD COLUMN {name} TEXT")

    conn.execute(
        """CREATE TABLE IF NOT EXISTS seen_phrases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            language TEXT NOT NULL,
            level TEXT NOT NULL,
            phrase TEXT NOT NULL,
            seen_at TEXT NOT NULL,
            UNIQUE(language, level, phrase)
        )"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS level_progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            language TEXT NOT NULL,
            level TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            UNIQUE(language, level)
        )"""
    )
    return conn


# ---- attempts ----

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
    language_b: str = "",
    level: str | None = None,
    round_id: str | None = None,
    mode: str = "echo",
) -> list[dict]:
    """Save one attempt.

    If round_id and phrase already exist in scores, replace (retry handling):
    only the last attempt per sentence counts toward total/records.
    """
    ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
    canon_level = canonical_level(level or length)
    with _connect() as conn:
        # Retry dedup: same round_id + phrase → keep only latest attempt.
        if round_id:
            rows = conn.execute(
                "SELECT id FROM scores WHERE round_id=? AND phrase=? ORDER BY id",
                (round_id, phrase),
            ).fetchall()
            if rows:
                keep_id = int(rows[-1]["id"])
                conn.execute(
                    """UPDATE scores SET ts=?, score=?, heard=?, length=?, model=?,
                              language=?, language_b=?, level=?, mode=? WHERE id=?""",
                    (ts, score, heard, length, model, language, language_b,
                     canon_level, mode, keep_id),
                )
                if len(rows) > 1:
                    ids_to_del = [int(r["id"]) for r in rows[:-1]]
                    conn.execute(
                        f"DELETE FROM scores WHERE id IN ({','.join('?' for _ in ids_to_del)})",
                        tuple(ids_to_del),
                    )
                return load_scores()

        conn.execute(
            """INSERT INTO scores (ts, score, phrase, heard, length, model,
                                   language, language_b, level, round_id, mode)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, score, phrase, heard, length, model,
             language, language_b, canon_level, round_id, mode),
        )
    return load_scores()


def add_attempt(round_id: str, language: str, level: str, score: int,
                phrase: str, heard: str, model: str, *,
                mode: str = "echo", language_b: str = "") -> list[dict]:
    return add_score(
        score, phrase, heard, level, model,
        language=language, language_b=language_b,
        level=level, round_id=round_id, mode=mode,
    )


def passing_levels(language: str = DEFAULT_LANGUAGE) -> set[str]:
    """Levels with passing round on record (sum based)."""
    settings = round_settings(language)
    size, pass_score = settings["size"], settings["pass_score"]
    threshold = pass_score * size
    with _connect() as conn:
        rows = conn.execute(
            "SELECT language, level, score, round_id FROM scores WHERE round_id IS NOT NULL"
        ).fetchall()
    rounds: dict[str, list] = {}
    for row in rows:
        if (row["language"] or "") == language:
            rounds.setdefault(row["round_id"], []).append(row)
    passed = set()
    for attempts in rounds.values():
        if len(attempts) < size:
            continue
        if sum(int(a["score"]) for a in attempts) >= threshold:
            lvl = canonical_level(attempts[-1]["level"])
            passed.add(lvl)
    return passed


def clear_scores() -> list[dict]:
    with _connect() as conn:
        conn.execute("DELETE FROM scores")
        conn.execute("DELETE FROM seen_phrases")
        conn.execute("DELETE FROM level_progress")
    return []


# ---- rounds view ----

def load_rounds(limit: int | None = None) -> list[dict]:
    scores = load_scores()
    grouped: dict[str, list[dict]] = {}
    order: list[str] = []
    for item in scores:
        rid = item.get("round_id") or f"legacy-{item.get('id')}"
        if rid not in grouped:
            grouped[rid] = []
            order.append(rid)
        grouped[rid].append(item)

    rounds: list[dict] = []
    for rid in order:
        attempts = grouped[rid]
        if not attempts:
            continue
        ordered = sorted(attempts, key=lambda x: int(x.get("id", 0)))
        # Retry fix: only last attempt per phrase counts — collapse duplicate
        # phrase rows within the same round (legacy DB may have 8-10 rows).
        by_phrase: dict[str, dict] = {}
        for attempt in ordered:
            key = attempt.get("phrase", "")
            by_phrase[key] = attempt
        sorted_attempts = sorted(by_phrase.values(), key=lambda x: int(x.get("id", 0)))
        total = sum(int(a.get("score", 0)) for a in sorted_attempts)
        count = len(sorted_attempts)
        latest_ts = ordered[-1].get("ts", "") if ordered else ""
        last = ordered[-1]
        # Languages: echo → language, mismatch/translate → language→language_b or language list
        lang_a = last.get("language") or DEFAULT_LANGUAGE
        lang_b = last.get("language_b") or ""
        rounds.append({
            "round_id": rid,
            "ts": latest_ts,
            "mode": last.get("mode") or (last.get("length") and "echo" if last.get("length") in OLD_LEVEL_MAP else "echo") or "echo",
            "language": lang_a,
            "language_b": lang_b,
            "languages": (lang_a, lang_b) if lang_b else (lang_a,),
            "level": canonical_level(last.get("level") or last.get("length") or LEVEL_IDS[0]),
            "model": last.get("model", ""),
            "scores": [int(a.get("score", 0)) for a in sorted_attempts],
            "total": total,
            "best": max((int(a.get("score", 0)) for a in sorted_attempts), default=0),
            "average": round(total / count) if count else 0,
            "count": count,
            "phrases": [a.get("phrase", "") for a in sorted_attempts],
            "heards": [a.get("heard", "") for a in sorted_attempts],
        })
    if limit is not None:
        rounds = rounds[-limit:]
    return rounds


# ---- rotation & unlock progress ----

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def seen_phrases_set(language: str, level: str) -> set[str]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT phrase FROM seen_phrases WHERE language=? AND level=?",
            (language, canonical_level(level)),
        ).fetchall()
    return {row["phrase"] for row in rows}


def mark_seen(language: str, level: str, phrases: list[str]) -> None:
    now = _now_iso()
    canon = canonical_level(level)
    with _connect() as conn:
        for text in phrases:
            conn.execute(
                "INSERT OR REPLACE INTO seen_phrases (language, level, phrase, seen_at) VALUES (?, ?, ?, ?)",
                (language, canon, text, now),
            )


def clear_seen(language: str | None = None, level: str | None = None) -> None:
    with _connect() as conn:
        if language is None:
            conn.execute("DELETE FROM seen_phrases")
        elif level is None:
            conn.execute("DELETE FROM seen_phrases WHERE language=?", (language,))
        else:
            conn.execute(
                "DELETE FROM seen_phrases WHERE language=? AND level=?",
                (language, canonical_level(level)),
            )


def increment_level_progress(language: str, level: str, count: int = 1) -> int:
    """Increment sentences counted toward unlocking next level. Returns new count."""
    canon = canonical_level(level)
    with _connect() as conn:
        row = conn.execute(
            "SELECT count FROM level_progress WHERE language=? AND level=?",
            (language, canon),
        ).fetchone()
        new_count = (int(row["count"]) if row else 0) + count
        conn.execute(
            "INSERT OR REPLACE INTO level_progress (language, level, count) VALUES (?, ?, ?)",
            (language, canon, new_count),
        )
        return new_count


def get_level_progress(language: str, level: str) -> int:
    with _connect() as conn:
        row = conn.execute(
            "SELECT count FROM level_progress WHERE language=? AND level=?",
            (language, canonical_level(level)),
        ).fetchone()
        return int(row["count"]) if row else 0


# ---- legacy aggregates ----

def best_score(scores: list[dict]) -> int:
    return max((int(s.get("score", 0)) for s in scores), default=0)


def _date_of(item: dict):
    """Parse ts (UTC) and convert to local date for streak checks."""
    try:
        raw = item.get("ts") or item.get("timestamp") or ""
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local = dt.astimezone()
        return local.date()
    except Exception:
        return None


def _parse_ts_local(ts_str: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(ts_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone()
    except Exception:
        return None


def local_when(timestamp: str) -> str:
    """Convert ISO UTC timestamp to local time string."""
    dt = _parse_ts_local(timestamp)
    if dt is None:
        return timestamp
    return dt.strftime("%d %b, %H:%M")


def best_by_level(scores: list[dict] | None = None) -> dict[str, int]:
    items = load_scores() if scores is None else scores
    bests: dict[str, int] = {}
    for item in items:
        level = canonical_level(item.get("level") or item.get("length") or LEVEL_IDS[0])
        score = int(item.get("score", 0))
        bests[level] = max(bests.get(level, 0), score)
    return bests


def best_total_by_level(scores: list[dict] | None = None) -> dict[str, int]:
    if scores is not None:
        grouped: dict[str, list[dict]] = {}
        for item in scores:
            rid = item.get("round_id") or f"legacy-{item.get('id')}"
            grouped.setdefault(rid, []).append(item)
        totals: dict[str, int] = {}
        for attempts in grouped.values():
            if not attempts:
                continue
            last = sorted(attempts, key=lambda x: int(x.get("id", 0)))[-1]
            lvl = canonical_level(last.get("level") or last.get("length") or LEVEL_IDS[0])
            tot = sum(int(a.get("score", 0)) for a in attempts)
            totals[lvl] = max(totals.get(lvl, 0), tot)
        return totals
    bests: dict[str, int] = {}
    for rnd in load_rounds():
        lvl = rnd.get("level", LEVEL_IDS[0])
        bests[lvl] = max(bests.get(lvl, 0), int(rnd.get("total", 0)))
    return bests


def best_total_by_mode_language_level() -> dict[str, dict[tuple[str, str], int]]:
    """Best total per (mode, (language, level)).

    Uses deduped rounds (only last attempt per sentence). Returns:
      {mode: {(lang_code, level): best_total, ...}, ...}
    lang_code is the primary language (and for translate/mismatch includes
    language_b as secondary but keyed by tuple of the displayed pair string?
    We key by raw lang code of primary language for grouping — Translate shows
    A→B separately via display label, but best is still tracked per A and level.
    For finer grouping, we key by (display_lang_pair, level) when lang_b present,
    otherwise (lang_a, level).
    """
    grouped: dict[str, dict[tuple[str, str], int]] = {}
    for rnd in load_rounds():
        mode = rnd.get("mode", "echo")
        lang_a = rnd.get("language", DEFAULT_LANGUAGE)
        lang_b = rnd.get("language_b", "")
        level = rnd.get("level", LEVEL_IDS[0])
        total = int(rnd.get("total", 0))
        # For Echo: key is lang_a; for Mismatch/Translate include pair when present
        # to keep Español→Deutsch separate from Español alone while still readable.
        if lang_b:
            lang_key = f"{lang_a}->{lang_b}"
        else:
            lang_key = lang_a
        key = (lang_key, level)
        grouped.setdefault(mode, {})
        grouped[mode][key] = max(grouped[mode].get(key, 0), total)
    return grouped


def available_modes() -> list[str]:
    seen = set()
    for rnd in load_rounds():
        seen.add(rnd.get("mode", "echo"))
    # Keep stable order: echo, mismatch, translate
    order = ["echo", "mismatch", "translate"]
    return [m for m in order if m in seen]


def streak_days(scores: list[dict] | None = None) -> int:
    items = load_scores() if scores is None else scores
    days = {v for v in (_date_of(item) for item in items) if v is not None}
    from datetime import date as date_cls
    today = date_cls.today()
    cursor = today if today in days else today - date_cls.resolution  # yesterday
    # timedelta for yesterday
    from datetime import timedelta
    if cursor not in days:
        cursor = today - timedelta(days=1)
    if cursor not in days and today not in days:
        return 0
    if today in days:
        cursor = today
    else:
        cursor = today - timedelta(days=1)
        if cursor not in days:
            return 0
    count = 0
    while cursor in days:
        count += 1
        cursor -= timedelta(days=1)
    return count


def weekly_average(scores: list[dict] | None = None, days: int = 7) -> int:
    items = load_scores() if scores is None else scores
    from datetime import date as date_cls, timedelta
    today = date_cls.today()
    start = today - timedelta(days=days - 1)
    values = []
    for item in items:
        when = _date_of(item)
        if when is not None and start <= when <= today:
            values.append(int(item.get("score", 0)))
    return round(sum(values) / len(values)) if values else 0
