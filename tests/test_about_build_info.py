"""Pure checks for the build stamp reader and the About card's structure."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "game"))

from build_info import (  # noqa: E402
    UNKNOWN,
    VERSION,
    build_commit,
    build_timestamp,
    display_version,
    local_build_date,
    stamp_paths,
)

ABOUT = (ROOT / "src" / "about.py").read_text(encoding="utf-8")
MAIN = (ROOT / "src" / "main.py").read_text(encoding="utf-8")


class BuildInfoTests(unittest.TestCase):
    def test_version_matches_the_app_contract(self):
        contract = (ROOT / "luma-app.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{VERSION}"', contract)
        self.assertTrue(display_version().startswith(VERSION))
        self.assertIn(f"({build_commit()})", display_version())

    def test_reads_a_real_stamp(self):
        with tempfile.TemporaryDirectory() as folder:
            stamp = Path(folder) / "stamp.py"
            stamp.write_text(
                "BUILD_COMMIT = 'abc1234'\n"
                "BUILD_TIMESTAMP = '2026-11-26T00:00:00Z'\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"SPITCH_BUILD_STAMP": str(stamp)}):
                self.assertEqual(stamp_paths(), (stamp,))
                self.assertEqual(build_commit(), "abc1234")
                self.assertEqual(build_timestamp(), "2026-11-26T00:00:00Z")
                built = local_build_date()
                self.assertIn("Nov 2026", built)
                self.assertNotIn("T00:00:00Z", built)

    def test_missing_stamp_is_honest(self):
        missing = ROOT / ".playground" / "local" / "no-such-stamp.py"
        with patch.dict(os.environ, {"SPITCH_BUILD_STAMP": str(missing)}):
            self.assertEqual(build_commit(), UNKNOWN)
            self.assertEqual(build_timestamp(), UNKNOWN)
            self.assertEqual(local_build_date(), UNKNOWN)

    def test_default_paths_cover_flatpak_then_source(self):
        with patch.dict(os.environ, {}, clear=True):
            paths = stamp_paths()
        self.assertEqual(paths[0], Path("/app/share/io.github.kikaraage.Spitch/_build_info_generated.py"))
        self.assertEqual(paths[1], ROOT / "tools" / "_build_info_generated.py")

    def test_description_matches_the_app_metadata(self):
        self.assertIn(
            'DESCRIPTION = "Challenge your speech against transcribing models"',
            ABOUT)
        meta = (ROOT / "data" / "io.github.kikaraage.Spitch.metainfo.xml").read_text(
            encoding="utf-8")
        self.assertIn(
            "<summary>Challenge your speech against transcribing models</summary>",
            meta)
        desktop = (ROOT / "data" / "io.github.kikaraage.Spitch.desktop").read_text(
            encoding="utf-8")
        self.assertIn(
            "Comment=Challenge your speech against transcribing models",
            desktop)


class AboutCardTests(unittest.TestCase):
    def test_about_follows_junos_modal_layout(self):
        self.assertIn("Gtk.Image", ABOUT)
        self.assertIn('IconOnlyButton("x", "Close")', ABOUT)
        self.assertIn('Button(display_version(), variant="fill", size="sm")', ABOUT)
        self.assertIn("identity.append(_spacer(8))", ABOUT)
        self.assertIn('"Built " + local_build_date()', ABOUT)
        self.assertIn("content.append(_spacer(16))", ABOUT)
        self.assertIn("content.append(_spacer(24))", ABOUT)
        self.assertIn("Card(child=content, padded=True)", ABOUT)
        self.assertIn('card.add_css_class("lumaui-dialog")', ABOUT)
        self.assertIn("LayerHost", ABOUT)
        self.assertIn("present_modal(", ABOUT)
        self.assertIn('Toast.show(host, "Version copied", kind="done")', ABOUT)
        self.assertEqual(ABOUT.count("set_halign(Gtk.Align.CENTER)"), 6)
        self.assertEqual(ABOUT.count("label.set_xalign(0.5)"), 2)
        self.assertNotIn("Inset", ABOUT)
        self.assertNotIn("About Spitch", ABOUT)

    def test_about_opens_from_the_app_menu_only(self):
        self.assertIn('Command("app.about", "About Spitch", self._about, icon="info")', MAIN)
        self.assertIn("def _about(self)", MAIN)
        self.assertIn("self._about_handle = show_about(self)", MAIN)
        self.assertNotIn("About", (ROOT / "src" / "settings.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
