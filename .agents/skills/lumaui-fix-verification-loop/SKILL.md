---
name: lumaui-fix-verification-loop
description: Verify a visual LumaUI fix at the widths and states where it fails, then run the contract and unit checks. Use when changing layout, responsive behaviour or component structure.
status: kept
---

# Verify a visual fix where it fails, not where it works

**Trigger:** You changed layout, clamp, pane or card structure and are about to report the fix done.

## Order of work

1. Capture the failure geometry. A max-width bug appears only at a wide window; a clipped card edge appears in the scroll viewport; a tally state needs a forced round. Check the smallest width, the largest width and the specific forced state.
2. Force states that are hard to reach. A tiny debug subclass that sets the state before a probe is faster than clicking through a live app.
3. Read the result. A clamp can look right in code and still be replaced by a later `set_child()` call.
4. Run the checks: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v`. Static checks do not catch visual clipping; geometry probes do not catch semantic regressions.

## Pitfall

Do not call a UI fix done on the strength of a code diff or a single screenshot. Preview screenshots return blank on this machine; use the headless structure/geometry probe and say so plainly. See `spitch-headless-preview-verify`.

## Verify

Check 360, 500 and 1024 px where the widget exists, in light and dark when the theme can be forced, and run both check commands.
