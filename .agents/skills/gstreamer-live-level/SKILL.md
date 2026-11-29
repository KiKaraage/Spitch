---
name: gstreamer-live-level
description: Use when adding a GStreamer level meter to a capture pipeline, or when level messages never arrive or the recorded WAV turns into float PCM.
---

# Read a live audio level without breaking the recording

**Trigger:** A `level` element is added to a capture pipeline and either the
level callback never fires, or the WAV that comes out can no longer be read by
`wave`/the transcriber.

## Lesson

- The bus watch from `bus.add_signal_watch()` is installed on the
  thread-default GLib context. If the worker pushed a fresh context and the
  loop was made with a bare `GLib.MainLoop()`, that loop attaches to the
  global default context and never dispatches a `message::element` callback.
  Create the loop with `GLib.MainLoop(GLib.MainContext.get_thread_default())`.
- A `level` element changes caps negotiation. An unqualified
  `audio/x-raw,rate=16000,channels=1` after it can become F32LE, so `wavenc`
  writes float WAV (format tag 3) that `wave.open` rejects. Pin
  `format=S16LE` (or the format the reader expects) in the WAV cap.
- The reading arrives as `message.get_structure().get_value("peak")`, a Python
  list of dBFS floats. `max()` over the channels is the level; use a floor for
  an empty or missing reading. The field is not a widget-safe value: hand it
  to the UI through a thread-safe holder polled on the GTK main loop.
- Send EOS once when ending a recording early and wait for the `eos` message
  before quitting the loop, so `wavenc` finalises the header.

## Verify

- A throwaway probe replaces `autoaudiosrc` with `audiotestsrc volume=0.2`,
  prints a peak around -14 dB, and shows that Done or the silence decision
  ends the capture before the full duration with a readable WAV.
- `/usr/bin/python3 -m py_compile src/*.py` and
  `/usr/bin/python3 -m unittest discover -s tests -v` pass.
