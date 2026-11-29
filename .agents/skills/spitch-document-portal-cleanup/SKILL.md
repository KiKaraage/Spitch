---
title: "Document portal mounts break private-X runtime cleanup"
kind: lesson
added_by: $PLAYGROUND_ACTOR
created: 2026-11-29T21:00:00+07:00
updated: 2026-11-29T21:00:00+07:00
verified: 2026-11-29
status: kept
paths: [docs/flatpak.md, .agents/skills/document-portal-recovery]
---

## Context

A headless probe starts a flatpak under `dbus-run-session` with a private
`XDG_RUNTIME_DIR`. The nested document portal then mounts private folders under
that runtime dir, so `rm -rf` on the runtime dir fails, even though the app is
done and the temp is otherwise safe to delete.

## Decision

Never clean up a `dbus-run-session` runtime dir by path after a nested document
portal has spun up. Reuse the established isolation setup: a fresh runtime dir is
created per probe, the port is fully torn down before the app exits, and the
runtime is left in place or removed only if the probe confirms no mounts remain.

## Consequences

- The flatpak rebuild and launch probes in `docs/flatpak.md` follow this rule.
- Any add-on probe that starts the app under a private bus and then removes its
  runtime dir should check for document-portal mounts first.

## Compare

- `document-portal-recovery` for restoring a mount that has already vanished.
- `preview-screenshot-blank-headless-verify` for the headless probe pattern.

## See also

- `spitch-stack-visible-child` — another probe pitfall on the same page
