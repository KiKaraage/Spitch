---
name: spitch-widget-logic-check
description: Use when a Spitch widget state or breakpoint cannot be covered by the unittest suite because plain python cannot import luma_appkit.
status: kept
---

# Test widget state outside the headless unit suite

**Trigger:** You added widget logic (a breakpoint, a panel, a checkbox, a tooltip) and `python3 -m unittest discover -s tests` cannot cover it.

## Lesson

Plain `python3` has no `luma_appkit` on `sys.path`, so `src/*.py` cannot be imported by the unit suite. `tests/test_scaffold.py` checks source text instead. Keep pure wording and derived values in `game/` or `src/models.py` and test those normally. For the remaining widget logic, run a throwaway script with the same Python, `PYTHONPATH` and private `dbus-run-session` as `.playground/run.toml`; see `spitch-headless-preview-verify` for that setup and `document-portal-recovery` for the isolated runtime dir the private bus needs.

Construct `Adw.Application(application_id="com.spitch.Spitch.check")` and `SpitchWindow(app)` directly. GTK prints `GApplication::startup` and menubar CRITICALs in this harness; they are harness noise, not app defects. Walk children with `get_first_child()` and `get_next_sibling()`, since GTK4 has no `get_n_children()`.

Harness details that cost time to rediscover:

- To count `Gtk.ListBox` rows, walk direct children. `descendants()` also yields every cell and breaks the count.
- A `TypeLabel` has `get_size_request()`, not `get_width_request()`; index the returned tuple for the width.
- To exercise the wide layout, present the window at 1024 px or set the breakpoint's properties directly. A harness that skips the breakpoint keeps the play panes stacked.
- Do not name an `Adw.Application` subclass method `run`. It shadows `Application.run(argv)`, so a callback passed to `GLib.timeout_add` gets the wrong argument. Name it `_run_check` or similar.
- `widget.translate_coordinates(dest, 0, 0)` returns two values in this binding, though older docs show three. Handle both shapes.
- `Gtk.Widget.do_snapshot(window, snapshot)` is not callable the way the vfunc name suggests. For an offscreen render use `Gtk.WidgetPaintable` with a bounded settle loop.
- The host GTK binding has no `Gtk.Widget.toggle_css_class()`. Use a pair of `add_css_class()` and `remove_css_class()` calls.

Assert concrete facts: the number of `Gtk.CheckButton`s, their labels and active states, breakpoint setter values, and that `SpitchWindow.views` maps trail names to the right pages. Report this as a functional check, not a screenshot check. When a screenshot is available, inspect pixels with `ffmpeg-ui-pixel-check`.

## Verify

The throwaway script prints PASS with the concrete counts, then `/usr/bin/python3 -m py_compile src/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v` pass. Delete the script from `.playground/local/` afterwards.
