---
name: spitch-headless-preview-verify
description: Prove a UI change when Preview screenshots come back blank. Use when a visual check is needed but the screenshot is plain white or unchanged.
status: kept
---

# A blank screenshot is not evidence of a blank app

**Trigger:** `playground_preview_screenshot` returns a plain white frame or the same frame after a change.

## Lesson

Verify runtime structure headlessly instead of guessing from pixels:

1. Build the window under an isolated private `dbus-run-session` with the same Python and `PYTHONPATH` as `.playground/run.toml`: create a runtime dir with `mktemp -d`, pass it as `XDG_RUNTIME_DIR`, and remove it after the run. A shared runtime dir lets the nested document portal unmount the host `doc` mount; see `document-portal-recovery`.
2. Walk the widget tree and print the properties that matter: child order, margins, orientation, breakpoints, visible child, label text.
3. Assert the numbers in a small throwaway script under `.playground/local/`, then delete it.
4. Run the real checks: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v`.

## Pitfall

A screenshot that happens to work once can be stale. Check the file's modification time against the change, and never report a visual fix from a single frame. Say plainly in the handoff that screenshots were blank and structure was checked headlessly.

## Verify

The headless probe prints the expected geometry, and both check commands pass. See `lumaui-fix-verification-loop` for the wider verification order.
