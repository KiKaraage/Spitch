---
title: "Headless probes read the visible stack child, not the hidden one"
kind: lesson
added_by: $PLAYGROUND_ACTOR
created: 2026-11-29T21:00:00+07:00
updated: 2026-11-29T21:00:00+07:00
verified: 2026-11-29
status: kept
paths: [tests, .playground, .agents/skills/spitch-headless-preview-verify]
---

## Context

Play page probes use `Gtk.Stack`, which only allocates the visible child. The
probe printed `feedback.retry_button.get_visible()` after the stack had moved to
`summary`; that property belongs to the hidden feedback child, so it reported
`True` through a wall of blank pixels.

## Decision

When walking a `Gtk.Stack`, resolve the child first: `child = stack.get_visible_child()`,
then read its properties, or walk `get_first_child().get_next_sibling()` for the
overlay order. Never print `get_visible()` on a widget you only know is inside
the stack, and never count visibility as on-screen evidence.

## Consequences

- `tests/test_scaffold.py` and the headless probes read state only from the
  visible child or from resolved children.
- Probes that want every state's geometry record it in the dump, so a later step
  can compare before/after without guessing which child is alive.

## See also

- `spitch-headless-preview-verify` for headless probe structure
