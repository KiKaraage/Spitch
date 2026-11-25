"""Contract checks for the inline challenger flow.

The unit suite runs on plain Python, which has no `luma_appkit` on its path, so
the widget contract is checked as source text. The state a person can actually
save (choice, BYO files, pause/cancel) is pure Python and runs here directly.
"""

import importlib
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


class InlineFlowContractTests(unittest.TestCase):
    def test_flow_is_a_page_with_no_modal_layer(self):
        source = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in (
            "class ChallengerFlow(Gtk.Box)",
            "class DownloadStates(Gtk.Box)",
            "class CustomChallengerView(Gtk.Box)",
            "def _download_use(self, _button=None)",
            "self.pending = self._initial_choice()",
            '"Download & use"',
            "DestructiveDialog.ask(",
            '"Stop this download?"',
        ):
            self.assertIn(part, source)
        for gone in ("LayerHost", "present_modal", "ChallengerDialog", "DialogContract"):
            self.assertNotIn(gone, source)

    def test_rows_have_one_sublabel_one_sentence_and_an_optional_glyph(self):
        source = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in (
            "ChoiceList(",
            "sublabel(item)",
            "TypeLabel(item.description, role=\"caption\", wrap=True)",
            'icons.image("check", pixel_size=16)',
            '"Downloaded"',
            "mark.set_visible(is_installed(item.repo, files_for(item)))",
        ):
            self.assertIn(part, source)
        for gone in ("item.hint", "Not downloaded", "Not downloaded yet"):
            self.assertNotIn(gone, source)

    def test_custom_flow_reports_loading_empty_and_error(self):
        source = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in (
            'self.find_state = "loading"',
            'self.find_state = "empty"',
            'self.find_state = "error"',
            "ListEmptyState(",
            "fetch_repo_files(",
            "sherpa_files(",
            "_DISABLED_DOWNLOAD",
            "self.download_button.set_sensitive(self.valid and not self.flow.manager.busy)",
        ):
            self.assertIn(part, source)

    def test_settings_uses_the_inline_flow_not_a_dialog(self):
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("from challenger import CUSTOM, ChallengerFlow", settings)
        self.assertIn("self.flow = ChallengerFlow(", settings)
        self.assertIn("on_discard=self._show_settings", settings)
        self.assertIn('self.pages.set_visible_child_name("challenger")', settings)
        self.assertNotIn("ChallengerDialog", settings)

    @unittest.skipIf(challenger is None, "luma_appkit is unavailable to this interpreter")
    def test_public_api_is_importable(self):
        self.assertTrue(hasattr(challenger, "ChallengerFlow"))
        self.assertTrue(hasattr(challenger, "CustomChallengerView"))
        self.assertTrue(hasattr(challenger, "DownloadStates"))
        self.assertFalse(hasattr(challenger, "ChallengerDialog"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
