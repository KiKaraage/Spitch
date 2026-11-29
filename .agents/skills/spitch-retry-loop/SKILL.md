---
title: "Retry paths are state-sensitive in six places, not one"
kind: lesson
added_by: $PLAYGROUND_ACTOR
created: 2026-11-29T21:00:00+07:00
updated: 2026-11-29T21:00:00+07:00
verified: 2026-11-29
status: kept
paths: [src/play.py, src/round.py, src/speech.py, src/main.py, src/records.py, tests/test_round.py, tests/test_scaffold.py]
---

## Context

A retry click looks like one button, but it has to land in seven places at once:
the engine keeps the score, the play page opens the round for Speaking, `set_result()`
replaces the attempt, `speech._speak` can start again, the home page refreshes, and
the summary stack picks up the new score. Anything left behind drops the player into
the idle state with no feedback.

## Decision

Model the loop in the engine instead of the page:
- `RoundEngine` owns whether the round is open for a retry (`retry_open`) and how
  many retries remain; a completed round's final sentence is popped by
  `open_for_retry()` so `current_phrase` is real again, and `retry()` appends the
  new attempt so the round is back to five.
- `PlayView._retry()` calls `open_for_retry()`, then only `_show("idle")`, so the
  next capture has a phrase and a result.

## Consequences

- The retry flow is verified by pure unit tests over the round sequence
  (`record` → `is_complete` → `open_for_retry` → `retry` → `retry_offer`), plus a
  headless probe that walks the same sequence through the play page.
- Any later retry change is a one-place edit instead of a six-way diff.

## Compare

- `feedback-retries-and-score-wash.md` for the scoring bands and the penalty.
- `preview-screenshot-blank-headless-verify.md` for why a headless probe beats a
  clickthrough.

## See also

- `spitch-stack-visible-child` for reading stack children safely
