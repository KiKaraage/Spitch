---
name: gtk-stack-homogeneous
description: Use when a Gtk.Stack built in Python raises AttributeError for set_homogeneous, or a stacked side switcher keeps a hidden page's full height.
status: kept
---

# GTK 4 splits stack homogeneity in two

**Trigger:** `stack.set_homogeneous(True)` raises `AttributeError: 'Stack' object has no attribute 'set_homogeneous'`.

## Lesson

PyGObject's `Gtk.Stack` exposes `set_hhomogeneous()` and `set_vhomogeneous()`, not a combined setter. Set both when a stack of equal-size value labels must not resize on a slide. The same split applies to `get_hhomogeneous()` / `get_vhomogeneous()`.

## Verify

Run the widget under Xvfb with the app's real GTK 4: constructing the window must not raise, and switching pages must keep the same allocation. Spitch's side switchers in `src/start_gate.py` use both setters with `SLIDE_LEFT` / `SLIDE_RIGHT` transitions and `reduced_motion()` to disable them.
