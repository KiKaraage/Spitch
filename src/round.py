"""A round of five bundled sentences, as pure state.

Scoring: sum of 5 sentence scores = 0-500, optimum 500.
Levels: Level 1..5 — higher = longer sentences, applicable to all modes.
Unlock: after N sentences completed at level L, level L+1 opens.
Passing uses total >= pass_score * size (e.g. 350).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from sentences import (
    DEFAULT_LANGUAGE,
    DEFAULT_LEVEL,
    LEVEL_IDS,
    UNLOCK_AFTER_SENTENCES,
    Phrase,
    _canonical_level,
    pick_phrases,
    round_settings,
    unlock_threshold,
)

RETRY_BELOW = 66
RETRY_LIMIT = 2
RETRY_PENALTY = 10


@dataclass
class Attempt:
    index: int
    phrase: Phrase
    heard: str = ""
    score: int = 0


@dataclass
class RoundEngine:
    languages: tuple[str, ...] = (DEFAULT_LANGUAGE,)
    level: str = DEFAULT_LEVEL
    mode: str = "echo"
    language_b: str = ""
    round_id: str = "round"
    rng: random.Random | None = None
    size: int = 5
    time_limit_seconds: int = 60
    pass_score: int = 70
    pass_total: int = 350
    unlock_after: int = UNLOCK_AFTER_SENTENCES
    phrases: list[Phrase] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    retries_used: int = 0
    retry_open: bool = False

    def __post_init__(self) -> None:
        self.level = _canonical_level(self.level)
        first = self.languages[0] if self.languages else DEFAULT_LANGUAGE
        settings = round_settings(first)
        self.size = settings["size"]
        self.time_limit_seconds = settings["time_limit_seconds"]
        self.pass_score = settings["pass_score"]
        self.pass_total = self.pass_score * self.size
        self.unlock_after = settings.get("unlock_after_sentences", UNLOCK_AFTER_SENTENCES)
        if not self.phrases:
            self.phrases = pick_phrases(self.languages, self.level, self.size, rng=self.rng)

    @property
    def completed(self) -> int:
        return len(self.attempts)

    @property
    def position(self) -> int:
        return min(self.completed + 1, self.size)

    @property
    def is_complete(self) -> bool:
        return self.completed >= self.size

    @property
    def current_phrase(self) -> Phrase | None:
        if self.is_complete:
            return None
        return self.phrases[self.completed]

    def record(self, heard: str, score: int) -> Attempt:
        if self.is_complete:
            raise ValueError("The round is already complete")
        if not 0 <= score <= 100:
            raise ValueError("A clarity score must be between 0 and 100")
        phrase = self.current_phrase
        assert phrase is not None
        attempt = Attempt(index=self.completed + 1, phrase=phrase, heard=heard, score=score)
        self.attempts.append(attempt)
        self.retries_used = 0
        self.retry_open = False
        return attempt

    def open_for_retry(self) -> None:
        if self.is_complete and self.attempts:
            self.attempts.pop()
            self.retry_open = True

    def retry_offer(self, score: int) -> tuple[bool, bool]:
        if score >= RETRY_BELOW or self.retries_used >= RETRY_LIMIT:
            return False, False
        return True, self.retries_used == RETRY_LIMIT - 1

    def retry(self, heard: str, score: int) -> Attempt:
        if self.retries_used >= RETRY_LIMIT:
            raise ValueError("No retries left for this sentence")
        was_open = self.retry_open
        if was_open:
            phrase = self.current_phrase
            if phrase is None:
                raise ValueError("There is no sentence to retry")
            self.retry_open = False
        elif not self.attempts:
            raise ValueError("There is no attempt to retry")
        else:
            phrase = self.attempts[-1].phrase
        self.retries_used += 1
        saved = max(0, score - RETRY_PENALTY) if self.retries_used == RETRY_LIMIT else score
        if was_open:
            attempt = Attempt(index=self.size, phrase=phrase, heard=heard, score=saved)
            self.attempts.append(attempt)
        else:
            attempt = self.attempts[-1]
            attempt.heard = heard
            attempt.score = saved
        return attempt

    def summary(self) -> dict:
        scores = [attempt.score for attempt in self.attempts]
        if not scores:
            return {
                "count": 0, "total": 0, "average": 0, "best": 0,
                "clears": 0, "passed": False,
                "level": self.level, "language": self.languages[0] if self.languages else DEFAULT_LANGUAGE,
                "mode": self.mode, "language_b": self.language_b,
            }
        total = sum(scores)
        average = round(total / len(scores)) if scores else 0
        return {
            "count": len(scores),
            "total": total,
            "average": average,
            "best": max(scores),
            "clears": sum(score >= self.pass_score for score in scores),
            "passed": total >= self.pass_total,
            "level": self.level,
            "language": self.languages[0] if self.languages else DEFAULT_LANGUAGE,
            "mode": self.mode,
            "language_b": self.language_b,
        }

    @property
    def passed(self) -> bool:
        return self.summary()["passed"]


def summary_note(summary: dict) -> str:
    total = summary.get("total", summary.get("average", 0) * 5)
    passed = summary.get("passed", False)
    if passed:
        return f"Total {total} / 500. The next level is open."
    if summary.get("average", 0) < 40:
        return f"Total {total} / 500. Keep going. Every round is practice; a passing round opens the next level."
    return f"Total {total} / 500. A passing round needs {350}."


def next_level(current: str) -> str | None:
    """Return level+1 id, or None if at max."""
    canon = _canonical_level(current)
    if canon not in LEVEL_IDS:
        return None
    idx = LEVEL_IDS.index(canon)
    if idx + 1 < len(LEVEL_IDS):
        return LEVEL_IDS[idx + 1]
    return None


def unlocked_levels(passed_levels, code: str = DEFAULT_LANGUAGE) -> tuple[str, ...]:
    """Legacy: open one at a time from passing set. Used for migration."""
    from sentences import levels as language_levels
    order = language_levels(code)
    opened = [order[0]] if order else []
    for previous, level in zip(order, order[1:]):
        canon_prev = _canonical_level(previous)
        # passed_levels may contain canonical or legacy — normalize on check
        normalized_passed = {_canonical_level(x) for x in passed_levels}
        if canon_prev in normalized_passed:
            opened.append(level)
        else:
            break
    return tuple(opened)


def unlocked_from_counts(progress_map: dict, code: str = DEFAULT_LANGUAGE) -> tuple[str, ...]:
    """Unlock based on sentences completed per level.

    progress_map: level_id -> sentences_done
    Logic: always unlock Level 1; if progress[level] >= unlock_threshold, unlock next.
    """
    from sentences import levels as language_levels
    order = language_levels(code)
    if not order:
        return (LEVEL_IDS[0],)
    opened = [order[0]]
    for cur in order:
        canon = _canonical_level(cur)
        count = progress_map.get(canon, 0)
        # Also accept raw key
        if count == 0:
            count = progress_map.get(cur, 0)
        threshold = unlock_threshold(code)
        if count >= threshold:
            nxt = next_level(canon)
            if nxt and nxt in order and nxt not in opened:
                opened.append(nxt)
                continue
        # stop chain if current not passed enough
        if canon in opened:
            # check if next should be open
            nxt = next_level(canon)
            if nxt and nxt not in opened:
                # Need progress on current to open next
                if count < unlock_threshold(code):
                    break
                opened.append(nxt)
        else:
            break
    # Ensure contiguous from start
    result = []
    for lvl in order:
        if not result:
            result.append(lvl)
        elif _canonical_level(result[-1]) in {_canonical_level(x) for x in opened} or result[-1] in opened:
            # If previous level's progress unlocks this one
            prev = result[-1]
            prev_count = progress_map.get(_canonical_level(prev), progress_map.get(prev, 0))
            if prev_count >= unlock_threshold(code) and lvl not in result:
                result.append(lvl)
            elif lvl in opened and lvl not in result:
                # Allow already unlocked regardless of count for backward compat
                result.append(lvl)
        if lvl in opened and lvl not in result:
            result.append(lvl)
    # Simple fallback: just return all levels whose unlock chain is satisfied
    # Re-compute cleanly: Level 1 always; each level unlocks next after threshold.
    clean: list[str] = []
    for i, lvl in enumerate(order):
        if i == 0:
            clean.append(lvl)
        else:
            prev = order[i - 1]
            pc = progress_map.get(_canonical_level(prev), progress_map.get(prev, 0))
            if pc >= unlock_threshold(code):
                clean.append(lvl)
            else:
                break
    return tuple(clean)


def is_unlocked(level: str, passing_levels, code: str = DEFAULT_LANGUAGE) -> bool:
    return _canonical_level(level) in {_canonical_level(x) for x in unlocked_levels(passing_levels, code)}
