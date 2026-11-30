---
name: lumaui-part-api-gotchas
description: Read the LumaUI part module before trusting what a keyword argument will draw. Use when a part looks right in code but wrong on screen, or when labels and visibility behave differently from their names.
status: kept
---

# A tempting keyword is not always a visible behaviour

**Trigger:** A LumaUI part offers a plausible kwarg and you assume what it draws.

## Lesson

Check the part's module in the kit source (`/var/home/ki/repo/luma/src/luma-platform/appkit/luma_appkit`) before relying on it:

- `ProgressLine(fraction, label=...)`: the label is for accessibility, not visible text. Add a separate `TypeLabel` if the number must be read.
- `ChoiceList` is explicitly single-choice. LumaUI 0.1 has no multiselect part; use `Checkbox` rows inside `Inset(padding="list")` when several options can be active.
- A card's padded class supplies its own inner padding. Adding matching margins on top doubles the inset.
- `Gtk.ScrolledWindow.set_child(x)` replaces its current child. Keep the clamp or box you want and fill it instead.

## Pitfall

Assuming semantics from an argument name gives invisible labels, hidden selections or doubled insets. None of these show up in a code diff.

## Verify

Read the part's module, then check the narrowest width and the widest width in the headless geometry probe or Preview.
