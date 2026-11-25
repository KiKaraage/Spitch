"""Headless checks for source-checkout versus installed data paths."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

import paths  # noqa: E402


class PathTests(unittest.TestCase):
    def test_checkout_needs_a_main_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(paths.in_source_checkout(root))
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("")
            self.assertTrue(paths.in_source_checkout(root))

    def test_installed_flag_wins_over_the_file_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "main.py").write_text("")
            with patch.dict(os.environ, {"SPITCH_INSTALLED": "1"}):
                self.assertFalse(paths.in_source_checkout(root))

    def test_writable_helpers_share_the_check(self):
        for name in ("game/storage.py", "src/models.py", "src/preferences.py"):
            with self.subTest(path=name):
                text = (ROOT / name).read_text(encoding="utf-8")
                self.assertIn("in_source_checkout", text)
                self.assertNotIn('(project / "src" / "main.py").exists()', text)

    def test_installed_launcher_sets_the_flag(self):
        launcher = (ROOT / "run").read_text(encoding="utf-8")
        self.assertIn("SPITCH_INSTALLED=1", launcher)
        self.assertIn("export PYTHONPATH SPITCH_INSTALLED", launcher)


if __name__ == "__main__":
    unittest.main(verbosity=2)
