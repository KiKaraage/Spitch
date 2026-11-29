"""Headless checks for the play page's live mic meter and silence-based Done.

The pure helpers live in speech.py, which imports GStreamer lazily, so they can
be tested without a display. The widget wiring is checked as source text here
because the headless check runtime cannot import luma_appkit.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

with tempfile.TemporaryDirectory() as tmp:
    os.environ["SPITCH_DATA_DIR"] = tmp
    import speech


class LevelTests(unittest.TestCase):
    def test_peak_db_takes_the_loudest_channel(self):
        self.assertEqual(speech.peak_db([-50.0, -20.0, -35.0]), -20.0)

    def test_missing_reading_sits_at_the_meter_floor(self):
        self.assertEqual(speech.peak_db(None), speech.LEVEL_FLOOR_DB)
        self.assertEqual(speech.peak_db([]), speech.LEVEL_FLOOR_DB)

    def test_level_fraction_maps_db_to_bars_and_clamps(self):
        self.assertAlmostEqual(speech.level_fraction(speech.LEVEL_FLOOR_DB), 0.0)
        self.assertAlmostEqual(speech.level_fraction(speech.LEVEL_CEIL_DB), 1.0)
        self.assertAlmostEqual(speech.level_fraction(-100.0), 0.0)
        self.assertAlmostEqual(speech.level_fraction(0.0), 1.0)
        middle = (speech.LEVEL_FLOOR_DB + speech.LEVEL_CEIL_DB) / 2
        self.assertAlmostEqual(speech.level_fraction(middle), 0.5)


class SilenceWatchTests(unittest.TestCase):
    def test_silence_without_voice_never_finishes(self):
        watch = speech.SilenceWatch()
        for now in (0.0, 1.0, 5.0, 30.0):
            self.assertFalse(watch.observe(speech.LEVEL_FLOOR_DB, now))

    def test_voice_then_two_seconds_of_quiet_finishes(self):
        watch = speech.SilenceWatch()
        self.assertTrue(watch.heard_voice is False)
        self.assertFalse(watch.observe(-30.0, 0.0))
        self.assertTrue(watch.heard_voice)
        self.assertFalse(watch.observe(speech.LEVEL_FLOOR_DB, 1.9))
        self.assertTrue(watch.observe(speech.LEVEL_FLOOR_DB, 2.0))

    def test_sound_after_voice_restarts_the_quiet_clock(self):
        watch = speech.SilenceWatch()
        watch.observe(-30.0, 0.0)
        watch.observe(-45.0, 1.0)  # between the thresholds: still sound
        self.assertFalse(watch.observe(speech.LEVEL_FLOOR_DB, 2.5))
        self.assertTrue(watch.observe(speech.LEVEL_FLOOR_DB, 3.0))

    def test_mid_level_noise_alone_is_not_voice(self):
        watch = speech.SilenceWatch()
        watch.observe(-45.0, 0.0)
        self.assertFalse(watch.observe(speech.LEVEL_FLOOR_DB, 20.0))

    def test_quiet_seconds_is_configurable(self):
        watch = speech.SilenceWatch(quiet_seconds=0.5)
        watch.observe(-30.0, 0.0)
        self.assertFalse(watch.observe(speech.LEVEL_FLOOR_DB, 0.4))
        self.assertTrue(watch.observe(speech.LEVEL_FLOOR_DB, 0.5))


class CaptureControlTests(unittest.TestCase):
    def test_level_and_finish_are_independent_thread_safe_flags(self):
        control = speech.CaptureControl()
        self.assertEqual(control.db, speech.LEVEL_FLOOR_DB)
        control.set_level(-25.0)
        self.assertEqual(control.db, -25.0)
        self.assertFalse(control.finish_requested)
        self.assertFalse(control.done)
        control.finish()
        self.assertTrue(control.finish_requested)
        self.assertFalse(control.done)
        control.mark_done()
        self.assertTrue(control.done)


class SourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.play = (ROOT / "src" / "play.py").read_text(encoding="utf-8")
        cls.speech = (ROOT / "src" / "speech.py").read_text(encoding="utf-8")

    def test_pipeline_reports_a_live_level(self):
        self.assertIn("level name=lvl", self.speech)
        self.assertIn('structure.get_name() != "level"', self.speech)
        self.assertIn('structure.get_value("peak")', self.speech)
        self.assertIn("control.set_level(db)", self.speech)
        self.assertIn("watch.observe(db", self.speech)
        # Level negotiation must not turn the WAV into float PCM: the
        # transcriber only reads 16- or 32-bit integer samples.
        self.assertIn("format=S16LE", self.speech)
        # The bus watch and the loop that dispatches it share one context.
        self.assertIn("GLib.MainLoop(GLib.MainContext.get_thread_default())", self.speech)
        # The original call stays intact for callers that do not need a meter.
        self.assertIn("record_wav(wav, seconds=seconds)", self.speech)

    def test_silence_finishes_only_after_voice(self):
        self.assertIn("QUIET_SECONDS = 2.0", self.speech)
        self.assertIn("VOICE_DB = -40.0", self.speech)
        self.assertIn("QUIET_DB = -50.0", self.speech)
        self.assertIn("class SilenceWatch:", self.speech)
        self.assertIn("pipe.send_event(Gst.Event.new_eos())", self.speech)

    def test_play_page_draws_the_meter_and_the_done_button(self):
        for part in ("Gtk.LevelBar(", "METER_BARS", "level_fraction(self._control.db)",
                     'Button("Done", variant="fill", on_click=self._done)',
                     "self._control.finish()", "control=self._control",
                     "self._control.done", "Mic level (simulated)"):
            self.assertIn(part, self.play)

    def test_meter_is_refreshed_and_stopped_with_the_turn(self):
        for part in ("GLib.timeout_add(METER_TICK_MS, self._tick_meter)",
                     "GLib.source_remove(self._meter_id)",
                     "self._stop_meter()", "self._stop_demo()"):
            self.assertIn(part, self.play)


if __name__ == "__main__":
    unittest.main(verbosity=2)
