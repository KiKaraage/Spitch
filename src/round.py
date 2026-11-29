"""A round of five bundled sentences, as pure state.

No GTK and no I/O live here: the play page renders this engine and feeds it
scores, while storage saves the attempts it produces. That keeps rounds easy to
drive from a headless test, including with simulated listening.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from sentences import (
    DEFAULT_LANGUAGE,
    DEFAULT_LEVEL,
    LEVEL_IDS,
    Phrase,
    pick_phrases,
    round_settings,
)

# A score under 66 can be retried at most twice; the last retry costs 10 points.
RETRY_BELOW = 66
RETRY_LIMIT = 2
RETRY_PENALTY = 10


@dataclass
class Attempt:
    """One scored sentence in a round."""

    index: int
    phrase: Phrase
    heard: str = ""
    score: int = 0


@dataclass
class RoundEngine:
    """Builds a round, advances it one sentence at a time, and summarises it."""

    languages: tuple[str, ...] = (DEFAULT_LANGUAGE,)
    level: str = DEFAULT_LEVEL
    round_id: str = "round"
    rng: random.Random | None = None
    size: int = 5
    time_limit_seconds: int = 60
    pass_score: int = 70
    phrases: list[Phrase] = field(default_factory=list)
    attempts: list[Attempt] = field(default_factory=list)
    retries_used: int = 0
    retry_open: bool = False

    def __post_init__(self) -> None:
        first = self.languages[0] if self.languages else DEFAULT_LANGUAGE
        settings = round_settings(first)
        self.size = settings["size"]
        self.time_limit_seconds = settings["time_limit_seconds"]
        self.pass_score = settings["pass_score"]
        if not self.phrases:
            self.phrases = pick_phrases(self.languages, self.level, self.size, rng=self.rng)

    @property
    def completed(self) -> int:
        return len(self.attempts)

    @property
    def position(self) -> int:
        """The 1-based number shown in the round tally."""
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
        """Score the current sentence and advance the round."""
        if self.is_complete:
            raise ValueError("The round is already complete")
        if not 0 <= score <= 100:
            raise ValueError("A clarity score must be between 0 and 100")
        phrase = self.current_phrase
        assert phrase is not None
        attempt = Attempt(index=self.completed + 1, phrase=phrase, heard=heard, score=score)
        self.attempts.append(attempt)
        self.retries_used = 0  # each sentence gets its own retries
        self.retry_open = False
        return attempt

    def open_for_retry(self) -> None:
        """Reopen the final sentence so Speak can answer it again.

        Without this, a low last sentence leaves the round complete: the play
        page has no current phrase, Speak does nothing and no feedback arrives.
        """
        if self.is_complete and self.attempts:
            self.attempts.pop()
            self.retry_open = True

    def retry_offer(self, score: int) -> tuple[bool, bool]:
        """Whether a just-scored attempt offers Retry, and whether it is the last one."""
        if score >= RETRY_BELOW or self.retries_used >= RETRY_LIMIT:
            return False, False
        return True, self.retries_used == RETRY_LIMIT - 1

    def retry(self, heard: str, score: int) -> Attempt:
        """Replace this sentence's attempt with a retry; the last one costs 10 points.

        A retry on the final sentence comes back from `open_for_retry()`, so the
        new attempt is appended instead of replacing the previous sentence's
        row. Records still keeps every attempt the player scores.
        """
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
        """The end-of-round numbers, from the attempts already recorded."""
        scores = [attempt.score for attempt in self.attempts]
        if not scores:
            return {"count": 0, "average": 0, "best": 0, "clears": 0, "passed": False}
        average = round(sum(scores) / len(scores))
        return {
            "count": len(scores),
            "average": average,
            "best": max(scores),
            "clears": sum(score >= self.pass_score for score in scores),
            "passed": average >= self.pass_score,
        }

    @property
    def passed(self) -> bool:
        return self.summary()["passed"]


def summary_note(summary: dict) -> str:
    """The honest line after the round's numbers: a kind nudge at a low score."""
    if summary["passed"]:
        return "The next level is open."
    if summary["average"] < 40:
        return ("Keep going. Every round is practice; a passing round "
                "opens the next level.")
    return "A passing round opens the next level."


def unlocked_levels(passing_levels, code: str = DEFAULT_LANGUAGE) -> tuple[str, ...]:
    """Levels open one at a time: a passing round opens the next one."""
    from sentences import levels as language_levels

    order = language_levels(code)
    opened = [order[0]]
    for previous, level in zip(order, order[1:]):
        if previous in passing_levels:
            opened.append(level)
        else:
            break
    return tuple(opened)


def is_unlocked(level: str, passing_levels, code: str = DEFAULT_LANGUAGE) -> bool:
    return level in unlocked_levels(passing_levels, code)
