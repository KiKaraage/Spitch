---
name: gtk-column-alignment
description: Use when table value columns drift between rows, a header misses its cells, numbers start at different x positions, xalign seems to do nothing, or max_width_chars truncates a value.
status: kept
---

# Measure the columns, then constrain them

**Trigger:** Spitch's Home history table (Level, Score, Date & Time) has cells that do not line up, or a value column clips at the phone width.

## Lesson

Four traps cause most drift:

1. `Gtk.Widget.set_size_request(w, -1)` sets a minimum, not a natural width. A long `Gtk.Label` still requests its whole text, so GTK allocates more than `w`. Constrain the natural request too with `set_max_width_chars(...)` on the inner label, or ellipsize and keep the full value in a tooltip.
2. `Gtk.Label.set_xalign(1.0)` does nothing when the label is allocated its natural width. Set `hexpand=True` on both the `TypeLabel` and its inner `label`, then set `xalign=1.0`. Spitch's Home cells use `set_halign(Gtk.Align.START)` and a homogeneous `Gtk.Grid`; keep that pairing when adding a column.
3. `Gtk.Expansion` shares extra space in proportion to natural request. Two rows whose level names differ in length start their scores at different x positions even when both cells expand. Use measured fixed column widths and put the expanding spacer after the last value column.
4. A header outside the table gets a different allocation from cells inside it. Keep the header in the same container as the body. Spitch's header is the first row of the `Gtk.Grid` built in `HomeView.refresh()`; do not move it into a separate box.

Measure instead of guessing character counts:

```python
_MEASURE_LABEL = Gtk.Label()

def text_width(value):
    _MEASURE_LABEL.set_label(str(value))
    return _MEASURE_LABEL.get_layout().get_pixel_size()[0] + 8
```

Use one cached label, take the maximum per column, add a small padding constant, and pass the same widths to the header and every row.

At 360 px a level name, a score and a date cannot share one line. Stack the value under its caption, or move the date to a tooltip and leave the full list in Records. Nothing should be lost.

## Verify

Force allocation with a small offscreen window and print each label's `get_allocation()`. Header and row labels for one column must share x and width. Capture at 360, 500 and 1024 px and watch for clipped values at the window edge, not just ellipsized captions. If a value is ellipsized, its full text must be reachable from a tooltip.
