---
name: lumaui-dialog-fixed-value-width
description: Use when setting a fixed width on a Stack or label in a LumaUI dialog has no effect, or side switcher buttons sit too far from the card edge.
status: kept
---

# Size the container, not only the inner label

**Trigger:** `Gtk.Stack.set_size_request(w, -1)` or `set_max_width_chars` on a `TypeLabel` does not produce the expected width inside a `Card` modal.

## Lesson

Two traps compound:

1. `set_size_request` is a **minimum**. A child's natural request still wins when the parent box has extra width. In `src/start_gate.py` the side switcher's `Gtk.Stack` asked for 288px but measured 424px because its `TypeLabel` children requested their full text width. Constrain the inner label's natural request as well (`set_max_width_chars` + ellipsize), and wrap the stack in a plain `Gtk.Box` with `hexpand=False` so it cannot take the row's spare width.
2. A modal `Card`'s width comes from the largest child's minimum request. The dialog asked for 400px but the wide switcher row pushed it to 488px. Once the value box is fixed, the card settles to its requested width; re-measure after fixing the child, do not guess the card number.

## Verify

Map the window under Xvfb, present the modal, wait one GLib tick for allocation, and print `get_width()` plus `translate_coordinates()` for the card and each switcher part. The value box must match its request on every language/challenger, and the chevron buttons must sit near the card edges. Screenshots are blank here; geometry is the proof.
