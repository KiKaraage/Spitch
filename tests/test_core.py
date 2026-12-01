"""Headless checks for Spitch's core game logic (no display needed)."""

import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The parked rules live in game/; the running app's utilities live in src/.
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

with tempfile.TemporaryDirectory() as tmp:
    os.environ["SPITCH_DATA_DIR"] = tmp
    import scoring
    import sentences
    import storage
    import inference
    import speech


class ScoringTests(unittest.TestCase):
    def test_exact_match_is_100(self):
        self.assertEqual(scoring.score_phrase("The cat sat.", "the cat sat")["score"], 100)

    def test_normalization(self):
        self.assertEqual(scoring.normalize("  It's a TEST, really!  "), "its a test really")

    def test_normalization_keeps_non_latin_scripts(self):
        self.assertEqual(scoring.normalize("القطة تنام على الأريكة."),
                         "القطة تنام على الأريكة")
        self.assertEqual(scoring.normalize("猫在这里。"), "猫在这里")
        arabic = scoring.score_phrase("القطة تنام على الأريكة", "القطة تنام على الأريكة")
        self.assertEqual(arabic["score"], 100)

    def test_simulation_keeps_non_latin_words(self):
        heard = scoring.simulate_listening("القطة تنام على الأريكة", 0.4)
        self.assertTrue(heard)
        self.assertGreater(scoring.score_phrase("القطة تنام على الأريكة", heard)["score"], 0)

    def test_closer_scores_higher(self):
        target = "She sells seashells by the seashore"
        close = scoring.score_phrase(target, "she sells seashells by the seashore")["score"]
        far = scoring.score_phrase(target, "the weather is quite nice today")["score"]
        self.assertGreater(close, far)
        self.assertEqual(close, 100)

    def test_partial_credit_for_typo(self):
        score = scoring.score_phrase("please pass the salt and pepper", "please pass the salt and peppr")["score"]
        self.assertTrue(80 < score < 100, score)

    def test_empty_heard_scores_zero(self):
        self.assertEqual(scoring.score_phrase("hello world", "")["score"], 0)

    def test_misheard_words_are_marked(self):
        marked = scoring.marked_heard("the cat sat on the mat", "the kat sat on the mat")
        self.assertEqual([word for word, _ in marked],
                         "the kat sat on the mat".split())
        self.assertEqual([word for word, bad in marked if bad], ["kat"])
        self.assertTrue(scoring.marked_heard("hello world", "hello world") ==
                        [("hello", False), ("world", False)])

    def test_verdict_scales(self):
        self.assertIn("clear", scoring.verdict(99)[0].lower())
        self.assertIn("hard", scoring.verdict(10)[0].lower())

    def test_simulation_returns_text(self):
        out = scoring.simulate_listening("the quick brown fox jumps over the lazy dog", 0.2)
        self.assertIsInstance(out, str)
        self.assertGreater(len(out), 5)


class PhraseTests(unittest.TestCase):
    def test_all_lengths_have_phrases(self):
        for key in sentences.LENGTHS:
            self.assertTrue(sentences.BANKS[key]["phrases"])

    def test_pick_never_repeats_immediately(self):
        previous = sentences.pick_phrase("basic")
        for _ in range(20):
            phrase = sentences.pick_phrase("basic", previous)
            self.assertNotEqual(phrase, previous)
            previous = phrase


class StorageTests(unittest.TestCase):
    def test_add_best_and_clear(self):
        storage.clear_scores()
        storage.add_score(50, "a phrase", "a phrase", "basic", "X/one")
        storage.add_score(90, "a phrase", "a phrase", "basic", "X/one")
        scores = storage.load_scores()
        self.assertEqual(len(scores), 2)
        self.assertEqual(storage.best_score(scores), 90)
        self.assertEqual(storage.clear_scores(), [])
        self.assertEqual(storage.load_scores(), [])

    def _add_on(self, score, when, level="simple"):
        with storage._connect() as conn:
            conn.execute(
                """INSERT INTO scores (ts, score, phrase, heard, length, model, language, level, round_id)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (when.isoformat() + "T12:00:00+00:00", score, "phrase", "heard",
                 level, "X/one", "en", level, "r-test"),
            )

    def test_best_by_level(self):
        storage.clear_scores()
        self._add_on(60, date.today(), "simple")
        self._add_on(88, date.today(), "simple")
        self._add_on(40, date.today(), "everyday")
        # Levels are now canonical level-1..level-5 (legacy simple→level-1)
        bests = storage.best_by_level()
        self.assertEqual(bests.get("level-1"), 88)
        self.assertEqual(bests.get("level-2"), 40)

    def test_streak_counts_consecutive_days(self):
        storage.clear_scores()
        today = date.today()
        for days_ago in (0, 1, 2, 4):
            self._add_on(70, today - timedelta(days=days_ago))
        self.assertEqual(storage.streak_days(), 3)
        storage.clear_scores()
        self._add_on(70, today - timedelta(days=1))
        self.assertEqual(storage.streak_days(), 1, "a streak survives until a day is missed")

    def test_weekly_average_ignores_old_scores(self):
        storage.clear_scores()
        self._add_on(80, date.today())
        self._add_on(60, date.today() - timedelta(days=6))
        self._add_on(0, date.today() - timedelta(days=30))
        self.assertEqual(storage.weekly_average(), 70)


class SpeechTests(unittest.TestCase):
    def test_default_model_is_a_hugging_face_id(self):
        self.assertIn("/", inference.DEFAULT_MODEL)

    def test_status_is_human_readable(self):
        self.assertIsInstance(inference.Recognizer().status(), str)

    def test_capture_and_inference_helpers_are_available(self):
        self.assertTrue(callable(speech.record_wav))
        self.assertTrue(callable(speech.capture_round))
        self.assertTrue(callable(inference.transcribe))
        self.assertTrue(callable(inference.clarity))


if __name__ == "__main__":
    unittest.main(verbosity=2)
