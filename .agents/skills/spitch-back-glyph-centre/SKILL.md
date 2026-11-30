---
name: spitch-back-glyph-centre
description: Centre LumaUI 0.1's icon-only back glyph in its button. Use when a PageHeader back chevron looks off-centre, on the play page or in Settings.
status: kept
---

# The back chevron sits at x=0 until you centre it

**Trigger:** An icon-only `PageHeader` back button shows its chevron pushed to one side.

## Lesson

LumaUI 0.1 packs the 20px glyph at x=0 inside a 30px button. The shared helper in `src/ui.py` fixes it by unparenting the glyph and putting it in a `Gtk.CenterBox`:

```python
glyph = header.bar.back_glyph
glyph.unparent()
back_centre = Gtk.CenterBox()
back_centre.set_center_widget(glyph)
header.bar.back.set_child(back_centre)
```

Call `centre_back_glyph(header)` on **every** page that uses a `PageHeader`, not just the first one. The glyph must be unparented first: GTK will not move a child that still has a parent.

## Pitfall

Fixing one header leaves the next one off-centre. The check in `tests/test_scaffold.py` counts the calls, so update it when adding a new page.

## Verify

Run the unit suite, then check the play and Settings headers at 360 px. Both chevrons must sit in the middle of their buttons.
