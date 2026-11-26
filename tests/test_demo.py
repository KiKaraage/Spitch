"""Pure checks for the SPITCH_DEMO screen routes and their data isolation."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "game"))

from demo import SCREENS, active, isolate_data, requested  # noqa: E402

PLAY = (ROOT / "src" / "play.py").read_text(encoding="utf-8")
MAIN = (ROOT / "src" / "main.py").read_text(encoding="utf-8")


class DemoEnvTests(unittest.TestCase):
    def test_every_screen_has_a_route(self):
        for screen in ("about", "home", "onboarding", "onboarding-choose",
                       "onboarding-ready", "play", "play-listening",
                       "play-feedback", "play-summary", "play-error",
                       "records", "settings", "settings-challenger"):
            self.assertIn(screen, SCREENS)

    def test_unknown_and_empty_values_are_ignored(self):
        for value in ("", "  ", "nonsense", "play-now"):
            with patch.dict(os.environ, {"SPITCH_DEMO": value}):
                self.assertEqual(requested(), "")
                self.assertFalse(active())

    def test_screen_is_stripped_and_lowercased(self):
        with patch.dict(os.environ, {"SPITCH_DEMO": "  PLAY-FEEDBACK  "}):
            self.assertEqual(requested(), "play-feedback")
            self.assertTrue(active())

    def test_demo_data_goes_to_a_scratch_folder(self):
        with patch.dict(os.environ, {"SPITCH_DEMO": "home"}, clear=True):
            isolate_data()
            self.assertEqual(
                Path(os.environ["SPITCH_DATA_DIR"]),
                ROOT / ".playground" / "local" / "demo" / "session" / "data",
            )
            self.assertEqual(
                Path(os.environ["SPITCH_PREFS_FILE"]),
                ROOT / ".playground" / "local" / "demo" / "session" / "preferences.json",
            )

    def test_a_probe_can_override_either_path(self):
        with patch.dict(os.environ, {
            "SPITCH_DEMO": "records",
            "SPITCH_DATA_DIR": "/tmp/spitch-probe-data",
            "SPITCH_PREFS_FILE": "/tmp/spitch-probe-prefs.json",
        }, clear=True):
            isolate_data()
            self.assertEqual(os.environ["SPITCH_DATA_DIR"], "/tmp/spitch-probe-data")
            self.assertEqual(os.environ["SPITCH_PREFS_FILE"], "/tmp/spitch-probe-prefs.json")

    def test_no_demo_means_no_env_changes(self):
        with patch.dict(os.environ, {}, clear=True):
            isolate_data()
            self.assertNotIn("SPITCH_DATA_DIR", os.environ)
            self.assertNotIn("SPITCH_PREFS_FILE", os.environ)


class DemoWiringTests(unittest.TestCase):
    def test_window_routes_after_present(self):
        self.assertIn("from demo import isolate_data, requested, route as demo_route", MAIN)
        self.assertIn("isolate_data()", MAIN)
        self.assertIn("demo_route(window)", MAIN)
        self.assertIn('demo_screen = requested()', MAIN)
        self.assertIn('subtitle=f"demo · {demo_screen}"', MAIN)
        self.assertIn("def show_home(self)", MAIN)

    def test_each_view_has_a_demo_entry(self):
        for name in ("play.py", "onboarding.py", "settings.py"):
            self.assertIn("def show_demo(self, state: str)", (ROOT / "src" / name).read_text(
                encoding="utf-8"))

    def test_demo_results_are_not_saved(self):
        self.assertIn("def set_result(self, score: int, heard: str, *, save: bool = True)", PLAY)
        self.assertIn("if save:\n            add_score(", PLAY)
        self.assertIn("if save and self._on_scored is not None:", PLAY)
        self.assertIn("self.set_result(score_phrase(phrase.text, heard)[\"score\"], heard, save=False)", PLAY)
        self.assertIn('"Heard (demo)" if self._demo else "Heard"', PLAY)


class DemoDialogTests(unittest.TestCase):
    def test_chooser_demos_land_on_a_visible_dialog(self):
        demo = (ROOT / "src" / "demo.py").read_text(encoding="utf-8")
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        for part in ('screen == "onboarding-choose"',
                     'window.onboarding.show_demo("choose")',
                     'screen == "settings-challenger"',
                     'window.settings.show_demo("challenger")'):
            self.assertIn(part, demo)
        self.assertIn("def show_demo(self, state: str)", onboarding)
        self.assertIn("def show_demo(self, state: str)", settings)
        self.assertIn("self.flow.present(self)", onboarding)
        self.assertIn("self.flow.present(self.chooser_button)", settings)
        # demo_route runs after present(), so the modal has a root and an opener.
        self.assertIn("window.present()", MAIN)
        self.assertIn("demo_route(window)", MAIN)

    def test_onboarding_ready_stays_labelled_as_demo(self):
        self.assertIn('"onboarding-ready"', (ROOT / "src" / "demo.py").read_text(
            encoding="utf-8"))
        self.assertIn('subtitle=f"demo · {demo_screen}"', MAIN)
        self.assertIn('self.pages.set_visible_child_name("ready")',
                      (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
