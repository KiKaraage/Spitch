#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Speech handling: capture the microphone, then run the audio through inference.

The capture flow — the worker thread, its GLib context and the temporary WAV —
lives here so the play page only has to draw the result.
"""

from __future__ import annotations

import threading
import wave
from pathlib import Path

from inference import clarity, transcribe
from storage import data_dir

_player = None


def clip_path() -> Path:
    """The last captured clip, kept beside the scores for replay after a round."""
    return data_dir() / "clips" / "last.wav"


def clip_duration(path: str | Path) -> float:
    """WAV duration in seconds, for the VoiceClip's time readout."""
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    return frames / rate if rate else 0.0


def play_clip(path: str | Path, on_end=None) -> None:
    """Play one captured clip through GStreamer, the Luma platform's audio stack."""
    global _player
    stop_clip()
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst

    Gst.init(None)
    pipe = Gst.ElementFactory.make("playbin", "spitch-clip")
    if pipe is None:
        raise RuntimeError("Clip playback is not available here.")
    bus = pipe.get_bus()
    bus.add_signal_watch()

    def on_message(_bus, message):
        if message.type in (Gst.MessageType.EOS, Gst.MessageType.ERROR):
            GLib.idle_add(finish, on_end)

    def finish(callback):
        stop_clip()
        if callback is not None:
            callback()
        return False

    bus.connect("message", on_message)
    pipe.set_property("uri", Path(path).resolve().as_uri())
    pipe.set_state(Gst.State.PLAYING)
    _player = (pipe, bus)


def stop_clip() -> None:
    """Stop replay so a new round or a page change never leaves audio running."""
    global _player
    if _player is not None:
        pipe, bus = _player
        pipe.set_state(Gst.State.NULL)
        bus.remove_signal_watch()
        _player = None


def record_wav(path: str | Path, seconds: float = 5.0) -> None:
    """Record from the default microphone to a 16 kHz mono WAV file.

    Uses GStreamer, which ships with the desktop. Raises on failure so the
    caller can fall back to demo mode. GStreamer is imported lazily because the
    headless checks import this module without a display.
    """
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst

    Gst.init(None)
    location = str(path)
    launch = (
        "autoaudiosrc ! audioconvert ! audioresample ! "
        "audio/x-raw,rate=16000,channels=1 ! wavenc ! "
        f"filesink location={location}"
    )
    pipe = Gst.parse_launch(launch)
    if pipe is None:
        raise RuntimeError("Could not build the audio capture pipeline.")

    loop = GLib.MainLoop()
    bus = pipe.get_bus()
    bus.add_signal_watch()

    def on_error(_bus, message):
        err, _debug = message.parse_error()
        loop.quit()
        raise RuntimeError(f"Audio capture failed: {err}")

    def on_eos(_bus, _message):
        loop.quit()

    bus.connect("message::error", on_error)
    bus.connect("message::eos", on_eos)

    def finish():
        pipe.send_event(Gst.Event.new_eos())
        return False

    GLib.timeout_add(int(seconds * 1000), finish)
    pipe.set_state(Gst.State.PLAYING)
    loop.run()
    pipe.set_state(Gst.State.NULL)
    bus.remove_signal_watch()


def capture_round(target: str, seconds: float, on_done, on_error, recognizer=None) -> None:
    """Record, transcribe and score in a worker thread.

    Both callbacks are scheduled on the GTK main loop with ``GLib.idle_add``:
    neither may touch widgets from the worker thread. The GLib context is
    pushed for the thread because ``record_wav`` runs its own main loop. The
    recognizer is the challenger chosen in Settings, or the default one.
    """
    def work() -> None:
        from gi.repository import GLib

        context = GLib.MainContext.new()
        GLib.MainContext.push_thread_default(context)
        try:
            folder = data_dir() / "clips"
            folder.mkdir(parents=True, exist_ok=True)
            wav = folder / "last.wav"
            record_wav(wav, seconds=seconds)
            heard = transcribe(wav, recognizer=recognizer)
            score = clarity(target, heard)
        except Exception as exc:  # no mic, or the ONNX engine is not installed
            GLib.idle_add(on_error, str(exc))
        else:
            GLib.idle_add(on_done, score, heard)
        finally:
            GLib.MainContext.pop_thread_default(context)

    threading.Thread(target=work, daemon=True).start()
