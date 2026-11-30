"""Headless checks for Preferences with new mode/language fields."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

with tempfile.TemporaryDirectory() as _tmp:
    os.environ["SPITCH_DATA_DIR"] = _tmp
    import preferences


class PreferencesModesTests(unittest.TestCase):
    def test_defaults(self):
        prefs = preferences.default_preferences()
        self.assertEqual(prefs.mode, "echo")
        self.assertEqual(prefs.language_a, "en")
        self.assertEqual(prefs.language_b, "en")
        self.assertEqual(prefs.byo_language, "")

    def test_legacy_file_without_new_fields(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "prefs.json"
            legacy = {
                "challenger": "whisper-tiny",
                "languages": ["en"],
                "byo_repo": "",
                "byo_files": [],
                "onboarding_done": False,
            }
            path.write_text(json.dumps(legacy), encoding="utf-8")
            loaded = preferences.load_preferences(path)
            self.assertEqual(loaded.mode, "echo")
            self.assertEqual(loaded.language_a, "en")
            self.assertEqual(loaded.language_b, "en")
            self.assertEqual(loaded.byo_language, "")
            self.assertEqual(loaded.challenger, "whisper-tiny")

    def test_invalid_mode_falls_back(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "prefs.json"
            payload = {
                "challenger": "whisper-tiny",
                "languages": ["en"],
                "byo_repo": "",
                "byo_files": [],
                "onboarding_done": False,
                "mode": "not-a-mode",
                "language_a": "en",
                "language_b": "de",
                "byo_language": "en",
            }
            path.write_text(json.dumps(payload), encoding="utf-8")
            loaded = preferences.load_preferences(path)
            self.assertEqual(loaded.mode, "echo")

    def test_full_roundtrip_via_temp_path(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "prefs.json"
            prefs = preferences.Preferences(
                challenger="whisper-base",
                languages=("en", "de"),
                byo_repo="",
                byo_files=(),
                onboarding_done=True,
                mode="translate",
                language_a="en",
                language_b="de",
                byo_language="fr",
            )
            preferences.save_preferences(prefs, path)
            self.assertTrue(path.is_file())
            loaded = preferences.load_preferences(path)
            self.assertEqual(loaded.challenger, "whisper-base")
            self.assertEqual(loaded.languages, ("en", "de"))
            self.assertEqual(loaded.onboarding_done, True)
            self.assertEqual(loaded.mode, "translate")
            self.assertEqual(loaded.language_a, "en")
            self.assertEqual(loaded.language_b, "de")
            self.assertEqual(loaded.byo_language, "fr")


if __name__ == "__main__":
    unittest.main(verbosity=2)
