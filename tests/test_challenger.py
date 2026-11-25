"""Contract checks for the reusable challenger dialog.

The unit suite runs on plain Python, which has no `luma_appkit` on its path, so
the widget contract is checked as source text. The state a person can actually
save (choice, BYO files, pause/cancel) is pure Python and runs here directly.
"""

import importlib
import inspect
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KIT = Path("/var/home/ki/repo/luma/src/luma-platform/appkit")
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "game"))
# The launcher's PYTHONPATH; absent on a bare interpreter, so imports below
# are guarded and the widget test skips rather than failing the whole suite.
if KIT.is_dir():
    sys.path.insert(0, str(KIT))

from downloads import DownloadCancelled, DownloadControl  # noqa: E402
from models import DEFAULT_CHALLENGER, sherpa_files  # noqa: E402
from preferences import Preferences, load_preferences, save_preferences  # noqa: E402

try:
    challenger = importlib.import_module("challenger")
except Exception:  # no kit or no GTK in this interpreter
    challenger = None

BYO_FILES = ("model-encoder.onnx", "model-decoder.onnx", "tokens.txt")


class SavedChoiceTests(unittest.TestCase):
    def test_custom_choice_round_trips_with_three_valid_files(self):
        self.assertEqual(sherpa_files(BYO_FILES), BYO_FILES)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            save_preferences(
                Preferences(challenger="custom", byo_repo="me/voice", byo_files=BYO_FILES),
                path,
            )
            loaded = load_preferences(path)
        self.assertEqual(loaded.challenger, "custom")
        self.assertEqual(loaded.byo_repo, "me/voice")
        self.assertEqual(loaded.byo_files, BYO_FILES)

    def test_invalid_custom_files_fall_back_without_a_fake_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            save_preferences(
                Preferences(challenger="custom", byo_repo="me/voice",
                            byo_files=("notes.txt",)),
                path,
            )
            loaded = load_preferences(path)
        self.assertEqual(loaded.challenger, DEFAULT_CHALLENGER)
        self.assertEqual(loaded.byo_repo, "me/voice")

    def test_unknown_challenger_falls_back_to_the_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            path.write_text('{"challenger": "not-a-model", "languages": ["en", "fr"]}',
                            encoding="utf-8")
            loaded = load_preferences(path)
        self.assertEqual(loaded.challenger, DEFAULT_CHALLENGER)
        self.assertEqual(loaded.languages, ("en", "fr"))


class DownloadControlTests(unittest.TestCase):
    def test_pause_resume_and_cancel_are_honest(self):
        control = DownloadControl()
        self.assertFalse(control.paused)
        self.assertFalse(control.cancelled)
        control.pause()
        self.assertTrue(control.paused)
        control.resume()
        self.assertFalse(control.paused)
        control.cancel()
        self.assertTrue(control.cancelled)
        with self.assertRaises(DownloadCancelled):
            control.check()


class DialogContractTests(unittest.TestCase):
    def test_public_api_is_wired_as_source(self):
        source = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in (
            "class ChallengerDialog(Card)",
            "def ask(cls, where: Gtk.Widget, host, on_close=None)",
            "def close(self) -> None:",
            "dialog.present(where)",
            "return dialog",
            "self.handle.cancel()",
            "on_close()",
        ):
            self.assertIn(part, source)

    def test_settings_calls_the_exact_public_api(self):
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("from challenger import ChallengerDialog", settings)
        self.assertIn("ChallengerDialog.ask(self, self.host, on_close=self._refresh_chooser)",
                      settings)

    @unittest.skipIf(challenger is None, "luma_appkit is unavailable to this interpreter")
    def test_public_api_is_importable(self):
        dialog = challenger.ChallengerDialog
        ask = inspect.signature(dialog.ask)
        self.assertEqual(list(ask.parameters), ["where", "host", "on_close"])
        self.assertEqual(ask.parameters["on_close"].default, None)
        self.assertTrue(inspect.isfunction(dialog.ask.__func__))
        self.assertEqual(list(inspect.signature(dialog.close).parameters), ["self"])
        self.assertTrue(callable(dialog.close))


if __name__ == "__main__":
    unittest.main(verbosity=2)
