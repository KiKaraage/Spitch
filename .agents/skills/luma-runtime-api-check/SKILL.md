---
name: luma-runtime-api-check
description: Use when adding a LumaUI part or a literal such as a tone, type role or variant that may differ between the source kit and the Flatpak runtime.
status: kept
---

# Check the installed runtime, not the source tree

**Trigger:** Code works against the local kit at `/var/home/ki/repo/luma` but raises inside Spitch's Flatpak on `org.projectluma.Platform//44`. The known case elsewhere was `ProgressLine(tone="warning")`: the source tree allowed `warning`, runtime 44 accepted only `accent`, `good`, `neutral`, `danger` and `chart`.

## Lesson

- The installed runtime wins whenever it disagrees with the source tree. Spitch pins `runtime-version = "44"` in `flatpak/com.spitch.Spitch.json`.
- Collect every `from luma_appkit import ...` with an AST walk over `src/`, then import those names in runtime 44 with `flatpak run --command=python3 org.projectluma.Platform//44 -c '...'`. Do not construct widgets that way; it segfaults without a display.
- Read the installed source under `/usr/lib/python3.14/site-packages/luma_appkit` and `/usr/share/luma-appkit` instead. For literal values, grep the installed constant before using a value the source tree happens to accept.
- When a value differs, map it in one pure helper in `src/models.py` or `game/` and test every level plus the default against the installed allowed set. Do not scatter the fallback across pages.
- For what a part actually draws, see `lumaui-part-api-gotchas`.

## Verify

- Every imported kit name imports cleanly in runtime 44.
- The mapping helper's tests cover every level and an unknown one.
- The changed screen renders in the installed Flatpak with no Python error.
