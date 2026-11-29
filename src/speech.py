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

# The GStreamer level element reports peak loudness in dBFS. These constants
# decide what lights the meter and what counts as a spoken sentence.
LEVEL_FLOOR_DB = -60.0
LEVEL_CEIL_DB = -6.0
VOICE_DB = -40.0
QUIET_DB = -50.0
QUIET_SECONDS = 2.0
LEVEL_INTERVAL_NS = 100_000_000  # 100 ms, matching the meter's UI refresh

# The worker thread hands its control to record_wav through thread-local state,
# keeping the public call the same for existing callers.
_capture = threading.local()


def peak_db(values) -> float:
    """The loudest channel of one GStreamer level reading, in dBFS."""
    try:
        return max(float(value) for value in values)
    except (TypeError, ValueError):
        return LEVEL_FLOOR_DB


def level_fraction(db: float) -> float:
    """Map a peak dBFS reading to 0.0..1.0 for the meter's vertical bars."""
    span = LEVEL_CEIL_DB - LEVEL_FLOOR_DB
    return min(1.0, max(0.0, (db - LEVEL_FLOOR_DB) / span))


class SilenceWatch:
    """Pure state: has a sentence been spoken, then was it quiet long enough?

    QUIET_DB sits below VOICE_DB so room noise between the two does not keep
    resetting the clock, but real sound above the quiet floor does.
    """

    def __init__(self, voice_db: float = VOICE_DB, quiet_db: float = QUIET_DB,
                 quiet_seconds: float = QUIET_SECONDS) -> None:
        self.voice_db = voice_db
        self.quiet_db = quiet_db
        self.quiet_seconds = quiet_seconds
        self.heard_voice = False
        self.last_sound: float | None = None

    def observe(self, db: float, now: float) -> bool:
        """Add one level sample; return True once the sentence is done."""
        if db >= self.quiet_db:
            self.last_sound = now
            if db >= self.voice_db:
                self.heard_voice = True
            return False
        if self.last_sound is None:
            self.last_sound = now
            return False
        return self.heard_voice and now - self.last_sound >= self.quiet_seconds


class CaptureControl:
    """Thread-safe link between the capture worker and the play page."""

    def __init__(self, quiet_seconds: float = QUIET_SECONDS) -> None:
        self._lock = threading.Lock()
        self._db = LEVEL_FLOOR_DB
        self._finish = threading.Event()
        self._done = threading.Event()
        self.quiet_seconds = quiet_seconds

    def set_level(self, db: float) -> None:
        with self._lock:
            self._db = db

    @property
    def db(self) -> float:
        with self._lock:
            return self._db

    def finish(self) -> None:
        """The player pressed Done: end the recording at the next safe point."""
        self._finish.set()

    @property
    def finish_requested(self) -> bool:
        return self._finish.is_set()

    def mark_done(self) -> None:
        """Recording has ended; transcription may still be running."""
        self._done.set()

    @property
    def done(self) -> bool:
        return self._done.is_set()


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


def record_wav(path: str | Path, seconds: float = 5.0,
               control: CaptureControl | None = None) -> None:
    """Record from the default microphone to a 16 kHz mono WAV file.

    A GStreamer ``level`` element reports peak loudness while the WAV is being
    written. The optional control lets the caller watch that level and stop the
    recording early, either because the player pressed Done or because a
    spoken sentence went quiet. Uses GStreamer, which ships with the desktop;
    raises on failure so the caller can fall back to demo mode. GStreamer is
    imported lazily because the headless checks import this module without a
    display.
    """
    import gi

    gi.require_version("Gst", "1.0")
    from gi.repository import GLib, Gst

    Gst.init(None)
    control = control if control is not None else getattr(_capture, "control", None)
    watch = SilenceWatch(
        quiet_seconds=control.quiet_seconds if control is not None else QUIET_SECONDS
    )
    location = str(path)
    launch = (
        "autoaudiosrc ! audioconvert ! "
        f"level name=lvl interval={LEVEL_INTERVAL_NS} ! "
        "audioresample ! audio/x-raw,format=S16LE,rate=16000,channels=1 ! "
        "wavenc ! "
        f"filesink location={location}"
    )
    pipe = Gst.parse_launch(launch)
    if pipe is None:
        raise RuntimeError("Could not build the audio capture pipeline.")

    # The bus watch is installed on the thread-default context, so the loop
    # that dispatches it must use that same context (a fresh MainLoop() alone
    # would attach to the global default and never see a level message).
    loop = GLib.MainLoop(GLib.MainContext.get_thread_default())
    bus = pipe.get_bus()
    bus.add_signal_watch()
    finishing = False

    def request_finish():
        """Send EOS once; the eos message ends the loop with a valid WAV."""
        nonlocal finishing
        if not finishing:
            finishing = True
            pipe.send_event(Gst.Event.new_eos())
        return False

    def on_error(_bus, message):
        err, _debug = message.parse_error()
        loop.quit()
        raise RuntimeError(f"Audio capture failed: {err}")

    def on_eos(_bus, _message):
        loop.quit()

    def on_element(_bus, message):
        structure = message.get_structure()
        if structure is None or structure.get_name() != "level":
            return
        db = peak_db(structure.get_value("peak"))
        if control is not None:
            control.set_level(db)
        if watch.observe(db, GLib.get_monotonic_time() / 1_000_000.0):
            request_finish()

    def check_control():
        if control is not None and control.finish_requested:
            request_finish()
        return not finishing

    bus.connect("message::error", on_error)
    bus.connect("message::eos", on_eos)
    bus.connect("message::element", on_element)

    GLib.timeout_add(100, check_control)
    GLib.timeout_add(int(seconds * 1000), request_finish)
    pipe.set_state(Gst.State.PLAYING)
    loop.run()
    pipe.set_state(Gst.State.NULL)
    bus.remove_signal_watch()


def capture_round(target: str, seconds: float, on_done, on_error, recognizer=None,
                  control: CaptureControl | None = None,
                  quiet_seconds: float = QUIET_SECONDS) -> CaptureControl:
    """Record, transcribe and score in a worker thread.

    Both callbacks are scheduled on the GTK main loop with ``GLib.idle_add``:
    neither may touch widgets from the worker thread. The GLib context is
    pushed for the thread because ``record_wav`` runs its own main loop. The
    recognizer is the challenger chosen in Settings, or the default one. The
    returned control carries the live level and lets the caller end the turn
    early; recording always stops cleanly before transcription starts.
    """
    control = control if control is not None else CaptureControl(quiet_seconds)

    def work() -> None:
        from gi.repository import GLib

        context = GLib.MainContext.new()
        GLib.MainContext.push_thread_default(context)
        _capture.control = control
        try:
            folder = data_dir() / "clips"
            folder.mkdir(parents=True, exist_ok=True)
            wav = folder / "last.wav"
            record_wav(wav, seconds=seconds)
            control.mark_done()
            heard = transcribe(wav, recognizer=recognizer)
            score = clarity(target, heard)
        except Exception as exc:  # no mic, or the ONNX engine is not installed
            GLib.idle_add(on_error, str(exc))
        else:
            GLib.idle_add(on_done, score, heard)
        finally:
            _capture.control = None
            GLib.MainContext.pop_thread_default(context)

    threading.Thread(target=work, daemon=True).start()
    return control
