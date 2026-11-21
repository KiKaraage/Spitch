"""Clarity scoring.

Compares what the model heard with the phrase the player was given. The result
is 0-100; higher means the model heard the player more clearly. Scoring is
word-based with partial credit for near misses, so a small typo is not the
same as a completely wrong word.
"""

from __future__ import annotations

import re
import random

_WORD = re.compile(r"[^a-z0-9\s]+")


def normalize(text: str | None) -> str:
    text = (text or "").lower().replace("’", "").replace("'", "")
    return " ".join(_WORD.sub(" ", text).split())


def _char_distance(a: str, b: str) -> int:
    """Levenshtein distance between two short strings."""
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(
                min(
                    current[j - 1] + 1,
                    previous[j] + 1,
                    previous[j - 1] + (0 if ca == cb else 1),
                )
            )
        previous = current
    return previous[-1]


def _word_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    longest = max(len(a), len(b))
    if longest == 0:
        return 1.0
    # Be generous on tiny words: a slip in "a" should not erase the word.
    floor = 0.5 if len(a) <= 2 or len(b) <= 2 else 0.35
    return max(floor, 1.0 - _char_distance(a, b) / longest)


def score_phrase(target: str, heard: str) -> dict:
    """Return a score and the normalized word lists used to reach it."""
    target_words = normalize(target).split()
    heard_words = normalize(heard).split()
    if not target_words or not heard_words:
        return {"score": 0, "target_words": target_words, "heard_words": heard_words}

    rows, cols = len(target_words) + 1, len(heard_words) + 1
    dp = [[0.0] * cols for _ in range(rows)]
    for i in range(1, rows):
        dp[i][0] = i
    for j in range(1, cols):
        dp[0][j] = j
    for i in range(1, rows):
        for j in range(1, cols):
            substitute = dp[i - 1][j - 1] + (1.0 - _word_similarity(target_words[i - 1], heard_words[j - 1]))
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, substitute)

    penalty = dp[-1][-1]
    denominator = max(len(target_words), len(heard_words))
    score = max(0, min(100, round((1.0 - penalty / denominator) * 100)))
    return {"score": score, "target_words": target_words, "heard_words": heard_words}


def verdict(score: int) -> tuple[str, str]:
    if score >= 95:
        return "Crystal clear", "The model heard almost every word."
    if score >= 80:
        return "Very clear", "Just a small slip here or there."
    if score >= 60:
        return "Good", "Most of your words came through."
    if score >= 40:
        return "A little muddy", "Slow down and open up your words."
    return "Hard to hear", "Try again, a little slower and louder."


def simulate_listening(target: str, strength: float = 0.16) -> str:
    """Make a deliberately imperfect 'heard' version, for the no-mic demo."""
    words = normalize(target).split()
    confusions = {"the": "a", "and": "an", "of": "ov", "is": "it", "to": "too"}
    heard = []
    for word in words:
        roll = random.random()
        if roll < strength * 0.5 and len(word) > 2:
            idx = random.randrange(len(word))
            heard.append(word[:idx] + word[idx + 1:])
        elif roll < strength and len(word) > 3:
            idx = random.randrange(len(word) - 1)
            heard.append(word[:idx] + word[idx + 1] + word[idx] + word[idx + 2:])
        elif roll < strength * 1.3:
            heard.append(confusions.get(word, word))
        else:
            heard.append(word)
    if len(words) > 6 and random.random() < strength:
        heard.pop(random.randrange(len(heard))) if heard else None
    return " ".join(heard)
