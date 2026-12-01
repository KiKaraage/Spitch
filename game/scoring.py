"""Clarity scoring.

Compares what the model heard with the phrase the player was given. The result
is 0-100; higher means the model heard the player more clearly. Scoring is
word-based with partial credit for near misses, so a small typo is not the
same as a completely wrong word.
"""

from __future__ import annotations

import random


def normalize(text: str | None) -> str:
    """Lowercase text and keep every script's letters and digits.

    The old ASCII-only filter erased Arabic, Hebrew, Cyrillic, Greek and CJK
    phrases entirely, so every round in those languages scored zero and the
    demo heard nothing. Word comparison stays word-based for spaced scripts;
    unspaced scripts compare as one token, which is still a fair near-miss
    score instead of a guaranteed failure.
    """
    text = (text or "").lower().replace("’", "").replace("'", "")
    return " ".join("".join(char if char.isalnum() else " " for char in text).split())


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


def _align(target_words: list[str], heard_words: list[str]) -> tuple[float, set[int]]:
    """Align the two word lists; return the penalty and the misheard heard indices.

    The table is the same one the score uses, so what gets marked is exactly
    what cost the player points: a near-miss substitution or an extra word.
    """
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

    bad: set[int] = set()
    i, j = rows - 1, cols - 1
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            similarity = _word_similarity(target_words[i - 1], heard_words[j - 1])
            if abs(dp[i][j] - (dp[i - 1][j - 1] + (1.0 - similarity))) < 1e-9:
                if similarity < 0.75:
                    bad.add(j - 1)
                i -= 1
                j -= 1
                continue
        if j > 0 and abs(dp[i][j] - (dp[i][j - 1] + 1)) < 1e-9:
            bad.add(j - 1)
            j -= 1
            continue
        if i > 0:
            i -= 1
            continue
        break
    return dp[-1][-1], bad


def _nospace_score(a_norm: str, b_norm: str) -> int:
    a = a_norm.replace(" ", "")
    b = b_norm.replace(" ", "")
    if not a or not b:
        return 0
    if a == b:
        return 100
    longest = max(len(a), len(b))
    dist = _char_distance(a, b)
    floor = 0.5 if len(a) <= 2 or len(b) <= 2 else 0.35
    sim = max(floor, 1.0 - dist / longest) if longest else 1.0
    return max(0, min(100, round(sim * 100)))


def score_phrase(target: str, heard: str) -> dict:
    """Return a score and the normalized word lists used to reach it."""
    target_norm = normalize(target)
    heard_norm = normalize(heard)
    target_words = target_norm.split()
    heard_words = heard_norm.split()
    if not target_words or not heard_words:
        return {"score": 0, "target_words": target_words, "heard_words": heard_words}

    # Word-level score
    penalty, _ = _align(target_words, heard_words)
    denominator = max(len(target_words), len(heard_words))
    word_score = max(0, min(100, round((1.0 - penalty / denominator) * 100)))

    # Space-insensitive: "bon jour" vs "bonjour" should not be penalized;
    # merging/splitting is a transcription quirk, not a mishearing.
    if target_norm.replace(" ", "") == heard_norm.replace(" ", ""):
        return {"score": 100, "target_words": target_words, "heard_words": heard_words}

    ns = _nospace_score(target_norm, heard_norm)
    score = max(word_score, ns)
    score = max(0, min(100, score))
    return {"score": score, "target_words": target_words, "heard_words": heard_words}


def marked_heard(target: str, heard: str) -> list[tuple[str, bool]]:
    """The heard words in order, paired with whether each one was misheard.

    The UI underlines the flagged words. Keeping this pure means the marking
    is tested without a display and uses the same alignment as the score.
    """
    target_norm = normalize(target)
    heard_norm = normalize(heard)
    words = heard_norm.split()
    if not words:
        return []
    # No underlining when only spaces differ
    if target_norm.replace(" ", "") == heard_norm.replace(" ", ""):
        return [(word, False) for word in words]
    _, bad = _align(target_norm.split(), words)
    return [(word, index in bad) for index, word in enumerate(words)]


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
