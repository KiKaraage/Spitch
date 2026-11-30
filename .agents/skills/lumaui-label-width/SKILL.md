---
name: lumaui-label-width
description: Diagnose GTK4/LumaUI labels that widen a clamp or split short text. Use when a clamp is ignored, a short count truncates or wraps mid-word, or a long sentence makes a card too wide.
status: kept
---

# Size the label before resizing the container

**Trigger:** `Adw.Clamp(maximum_size=N)` is set but content still fills the window, or a short count splits or truncates in a tight row.

## Two causes of a clamp that does nothing

1. The clamp was replaced by a later `scroll.set_child(content)`. Keep a reference and fill the clamp instead.
2. A child exceeds the cap with its minimum width. `Gtk.Label` requests its whole unbroken string unless it can wrap or ellipsize; a long word in two columns doubles the damage.

## One rule for long and short labels

- Long values in a row: ellipsize and keep the full value in a tooltip.
- Long values in a grid or card: pass `wrap=True`, which lowers the minimum width to the longest word.
- Short counts and statuses: reserve width and never ellipsize. Ellipsizing "3 of 5" loses the meaning.
- Short statuses: never use `wrap=True`. It uses word-character wrapping and can split "ok" into "o-" / "k".

## Why

`TypeLabel`'s inner label is left-aligned by default. Centre the words with `label.label.set_xalign(0.5)` when needed; never set CSS `font-size` or `max-width` on a type role.

## Verify

Probe with the longest advanced-level sentence and with a short tally label at 360 px and 1024 px. The card must stay inside the clamp and the tally must stay readable.
