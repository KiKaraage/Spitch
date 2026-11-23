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
