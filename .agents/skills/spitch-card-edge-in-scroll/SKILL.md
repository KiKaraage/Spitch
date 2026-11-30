---
name: spitch-card-edge-in-scroll
description: Keep Luma card rings and shadows clear of a scroll viewport. Use when a card's left or bottom edge looks cut off inside Home or the play page.
status: kept
---

# The viewport clips what a card draws outside its box

**Trigger:** A card flush with a `Gtk.ScrolledWindow` loses its 1px ring and drop shadow on one side.

## Lesson

A Luma `Card` draws its ring and shadow *outside* its box. The scroll viewport clips at its own edges, so the inset must live **inside** the scrolled content, not on the outer page:

- Home: the page has no side or bottom margin; `content` carries the margins, and a small header margin keeps the gap under a sticky header.
- Play: the page only insets its header; `self.panes` carries the inset on all four sides.

## Pitfall

Moving the inset to the outer page makes the card edges look clipped again, even though the code looks tidier. Do not remove the Result/Score line's bottom margin as a fix for this; it was restored for a reason (see the result-line-margin-misread mistake note).

## Verify

Check the left and bottom edges of the first and last card at 360 px and 1024 px. The headless geometry probe in the journal checks the same margins; rerun the unit suite after any change.
