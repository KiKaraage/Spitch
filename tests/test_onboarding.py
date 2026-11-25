"""Pure checks for the persisted first-run setup flag.

The page itself needs GTK and is checked by the headless widget probe; this
suite covers the saved state a player can actually carry between runs.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "game"))

from preferences import (  # noqa: E402
    Preferences,
    default_preferences,
    load_preferences,
    save_preferences,
)

BYO_FILES = ("model-encoder.onnx", "model-decoder.onnx", "tokens.txt")


class OnboardingFlagTests(unittest.TestCase):
    def test_default_is_not_done(self):
        self.assertIs(default_preferences().onboarding_done, False)
        self.assertIs(Preferences().onboarding_done, False)

    def test_done_flag_round_trips_with_the_existing_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            save_preferences(
                Preferences(challenger="custom", languages=("en", "fr"),
                            byo_repo="me/voice", byo_files=BYO_FILES,
                            onboarding_done=True),
                path,
            )
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertIs(raw["onboarding_done"], True)
            loaded = load_preferences(path)
        self.assertIs(loaded.onboarding_done, True)
        self.assertEqual(loaded.challenger, "custom")
        self.assertEqual(loaded.languages, ("en", "fr"))
        self.assertEqual(loaded.byo_repo, "me/voice")
        self.assertEqual(loaded.byo_files, BYO_FILES)

    def test_false_flag_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            save_preferences(Preferences(challenger="whisper-base",
                                         onboarding_done=False), path)
            self.assertIs(load_preferences(path).onboarding_done, False)

    def test_legacy_file_without_the_flag_defaults_to_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            path.write_text(json.dumps({
                "challenger": "whisper-base",
                "languages": ["en", "fr"],
                "byo_repo": "",
                "byo_files": [],
            }), encoding="utf-8")
            loaded = load_preferences(path)
        self.assertIs(loaded.onboarding_done, False)
        self.assertEqual(loaded.challenger, "whisper-base")
        self.assertEqual(loaded.languages, ("en", "fr"))

    def test_a_missing_or_malformed_flag_is_never_done(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "preferences.json"
            self.assertIs(load_preferences(path).onboarding_done, False)
            for value in ("true", 1, None, []):
                with self.subTest(value=value):
                    path.write_text(json.dumps({"onboarding_done": value}),
                                    encoding="utf-8")
                    self.assertIs(load_preferences(path).onboarding_done, False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
