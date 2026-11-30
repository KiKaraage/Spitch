---
name: gtk-accessible-state-types
description: Use when a GTK accessible state is set with an enum and GTK warns that G_VALUE_HOLDS_INT failed, or a checkbox state is invisible to a screen reader.
status: kept
---

# Pass plain integers to update_state

**Trigger:** A Spitch checkbox row calls `button.update_state([Gtk.AccessibleState.CHECKED], [Gtk.AccessibleTristate.TRUE])` and the launch log prints `g_value_get_int: assertion 'G_VALUE_HOLDS_INT (value)' failed`.

## Lesson

The CHECKED state is stored as an integer in this GTK binding. A `Gtk.AccessibleTristate` member is an enum object, so PyGObject cannot pack it into the expected `gint` and silently drops the state. Screen readers then see no checked state even though the visible `Checkbox` mark toggles.

Use `int(checked)` or `int(mark.checked)` in both the initial state and the toggle callback. Keep the visible `Checkbox` as the source of truth; `update_state` only mirrors it for assistive technology. The same rows exist in `src/settings.py` (languages) and `src/challenger.py` (bring-your-own files), so fix both when the symptom appears.

## Verify

Launch the app under an isolated private bus with a scratch `SPITCH_PREFS_FILE`: create a runtime dir with `mktemp -d`, run `XDG_RUNTIME_DIR="$runtime" xvfb-run -a dbus-run-session -- ./run`, then remove the dir; see `document-portal-recovery`. Let it run for a few seconds, and confirm the log contains no `g_value_get_int` warning and no traceback. Then `/usr/bin/python3 -m py_compile src/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v` pass. For the widget behaviour itself, see `spitch-widget-logic-check`.
