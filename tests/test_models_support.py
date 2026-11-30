"""Headless checks for supports_language helper."""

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
    import models


class SupportsLanguageTests(unittest.TestCase):
    def test_english_only_matches_en(self):
        en_only = models.Challenger(
            id="test-en",
            name="Test EN",
            description="",
            languages="English only",
            repo="a/b",
            variants={"int8": ("e.onnx", "d.onnx", "t.txt")},
            size_mb=1,
            language="en",
        )
        self.assertTrue(models.supports_language(en_only, "en"))
        self.assertFalse(models.supports_language(en_only, "de"))
        self.assertFalse(models.supports_language(en_only, "fr"))

    def test_multilingual_supports_any_code(self):
        multi = models.Challenger(
            id="test-multi",
            name="Test Multi",
            description="",
            languages="All 20 languages",
            repo="a/b",
            variants={"int8": ("e.onnx", "d.onnx", "t.txt")},
            size_mb=1,
            language="",
        )
        self.assertTrue(models.supports_language(multi, "en"))
        self.assertTrue(models.supports_language(multi, "de"))
        self.assertTrue(models.supports_language(multi, "xx"))

    def test_unknown_code_for_pinned_language(self):
        en_only = models.Challenger(
            id="test-en2",
            name="Test EN2",
            description="",
            languages="English only",
            repo="a/b",
            variants={"int8": ("e.onnx", "d.onnx", "t.txt")},
            size_mb=1,
            language="en",
        )
        self.assertFalse(models.supports_language(en_only, "zz"))
        self.assertFalse(models.supports_language(en_only, ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
