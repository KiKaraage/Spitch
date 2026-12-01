"""Headless checks for bundled language banks, rounds and attempt storage."""

import os
import random
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

DATA_DIR = tempfile.TemporaryDirectory()
os.environ["SPITCH_DATA_DIR"] = DATA_DIR.name

import scoring  # noqa: E402
import sentences  # noqa: E402
import storage  # noqa: E402
import round as round_module  # noqa: E402
from round import RoundEngine, summary_note, unlocked_levels  # noqa: E402


class SentenceFileTests(unittest.TestCase):
    def test_twenty_languages_are_bundled(self):
        self.assertEqual(len(sentences.available_languages()), 20)
        for code in sentences.available_languages():
            with self.subTest(language=code):
                data = sentences.load_language(code)
                self.assertEqual(data["language"], code)
                self.assertEqual([level["id"] for level in data["levels"]], list(sentences.LEVEL_IDS))
                self.assertTrue(all(len(level["phrases"]) >= 5 for level in data["levels"]))

    def test_round_settings_stay_within_the_cap(self):
        for code in sentences.available_languages():
            settings = sentences.round_settings(code)
            self.assertEqual(settings["size"], 5)
            self.assertTrue(30 <= settings["time_limit_seconds"] <= 60)
            self.assertTrue(0 <= settings["pass_score"] <= 100)

    def test_picking_avoids_an_immediate_repeat(self):
        first = sentences.pick_phrases(("en",), "simple", 5, rng=random.Random(1))
        second = sentences.pick_phrases(("en",), "simple", 5, previous=first[0].text,
                                       rng=random.Random(2))
        self.assertEqual(len(second), 5)
        self.assertEqual(len({phrase.text for phrase in second}), 5)
        self.assertNotIn(first[0].text, [phrase.text for phrase in second])

    def test_picking_can_mix_languages(self):
        picked = sentences.pick_phrases(("en", "es"), "simple", 5, rng=random.Random(7))
        self.assertTrue(all(phrase.language in ("en", "es") for phrase in picked))
        self.assertEqual(len({phrase.text for phrase in picked}), 5)

    def test_old_bank_names_still_resolve(self):
        self.assertIs(sentences.BANKS["basic"], sentences.BANKS["simple"])
        self.assertEqual(sentences.pick_phrase("long") in sentences.BANKS["long"]["phrases"], True)


class RoundEngineTests(unittest.TestCase):
    def make_round(self):
        return RoundEngine(languages=("en",), level="simple", round_id="test-round",
                           rng=random.Random(3))

    def test_round_has_five_sentences_and_a_tally(self):
        game = self.make_round()
        self.assertEqual(len(game.phrases), 5)
        self.assertFalse(game.is_complete)
        self.assertEqual(game.position, 1)
        self.assertEqual(game.time_limit_seconds, 60)

    def test_recording_advances_and_finishes_the_round(self):
        game = self.make_round()
        for number, score in enumerate((90, 80, 70, 60, 50), start=1):
            attempt = game.record("heard words", score)
            self.assertEqual(attempt.index, number)
            self.assertEqual(attempt.phrase.language, "en")
            self.assertEqual(game.position, min(number + 1, 5))
        self.assertTrue(game.is_complete)
        self.assertIsNone(game.current_phrase)
        with self.assertRaises(ValueError):
            game.record("too late", 50)

    def test_rejects_an_out_of_range_score(self):
        with self.assertRaises(ValueError):
            self.make_round().record("heard", 101)

    def test_summary_counts_a_passing_round(self):
        game = self.make_round()
        for score in (90, 80, 70, 60, 50):
            game.record("heard", score)
        summary = game.summary()
        self.assertEqual(summary["count"], 5)
        self.assertEqual(summary["total"], 350)
        self.assertEqual(summary["best"], 90)
        self.assertEqual(summary["clears"], 3)
        self.assertTrue(summary["passed"])
        self.assertEqual(summary["average"], 70)
        self.assertTrue(game.passed)

    def test_summary_note_encourages_a_low_round(self):
        low = round_module.summary_note({"average": 0, "total": 0, "passed": False})
        self.assertIn("Keep going", low)
        self.assertIn("500", low)
        passed = round_module.summary_note({"average": 80, "total": 400, "passed": True})
        self.assertIn("next level", passed.lower())
        self.assertIn("500", passed)

    def test_simulated_listening_drives_a_whole_round(self):
        game = self.make_round()
        while not game.is_complete:
            phrase = game.current_phrase
            assert phrase is not None
            heard = scoring.simulate_listening(phrase.text, 0.2)
            game.record(heard, scoring.score_phrase(phrase.text, heard)["score"])
        self.assertEqual(game.completed, 5)
        self.assertTrue(0 <= game.summary()["average"] <= 100)

    def test_levels_unlock_one_at_a_time(self):
        # Now Level 1..5 with sentence-count unlock, but unlocked_levels() still exists for legacy
        self.assertEqual(unlocked_levels(set()), ("level-1",))
        self.assertEqual(unlocked_levels({"level-1"}), ("level-1", "level-2"))
        self.assertEqual(unlocked_levels({"level-1", "level-2"}),
                         ("level-1", "level-2", "level-3"))
        # Also accepts legacy ids via canonical mapping
        self.assertEqual(unlocked_levels({"simple"}), ("level-1", "level-2"))

    def test_low_score_offers_a_retry_and_the_second_one_is_final(self):
        game = self.make_round()
        game.record("half heard", 60)
        self.assertEqual(game.retry_offer(60), (True, False))
        first = game.retry("clearer words", 62)
        self.assertEqual(first.score, 62)
        self.assertEqual(game.completed, 1)  # same sentence, not a new one
        self.assertEqual(game.retry_offer(62), (True, True))

    def test_final_retry_costs_ten_points_and_ends_retries(self):
        game = self.make_round()
        game.record("half heard", 60)
        game.retry("almost", 62)
        final = game.retry("much clearer", 80)
        self.assertEqual(final.score, 70)
        self.assertEqual(game.attempts, [final])
        self.assertEqual(game.retry_offer(70), (False, False))
        with self.assertRaises(ValueError):
            game.retry("too late", 90)

    def test_a_clear_retry_ends_retries_without_a_penalty(self):
        game = self.make_round()
        game.record("muddy", 40)
        attempt = game.retry("clear", 90)
        self.assertEqual(attempt.score, 90)
        self.assertEqual(game.retry_offer(90), (False, False))

    def test_summary_uses_the_final_retry_score(self):
        game = self.make_round()
        game.record("muddy", 40)
        game.retry("still low", 50)
        game.retry("clear", 90)
        self.assertEqual(game.summary()["count"], 1)
        self.assertEqual(game.summary()["average"], 80)

    def test_a_new_sentence_gets_its_own_retries(self):
        game = self.make_round()
        game.record("muddy", 40)
        game.retry("still low", 50)
        game.retry("clear", 80)
        game.record("next sentence", 30)
        self.assertEqual(game.retry_offer(30), (True, False))

    def test_last_sentence_reopens_for_a_retry_after_the_round_finishes(self):
        game = self.make_round()
        for score in (90, 80, 70, 60, 50):
            game.record("heard", score)
        self.assertTrue(game.is_complete)
        self.assertIsNone(game.current_phrase)
        game.open_for_retry()
        self.assertFalse(game.is_complete)
        self.assertEqual(game.current_phrase, game.phrases[4])
        first = game.retry("clearer", 60)
        self.assertEqual(first.index, 5)
        self.assertEqual(first.phrase, game.phrases[4])
        self.assertEqual(len(game.attempts), 5)
        self.assertEqual(game.summary()["average"], 72)
        game.open_for_retry()
        second = game.retry("still low", 50)
        self.assertEqual(second.score, 40)  # final retry: 10 points off
        self.assertEqual(len(game.attempts), 5)
        self.assertTrue(game.is_complete)
        self.assertEqual(game.retry_offer(40), (False, False))
        with self.assertRaises(ValueError):
            game.retry("one too many", 90)


class StorageTests(unittest.TestCase):
    def setUp(self):
        storage.clear_scores()

    def test_attempts_keep_their_round_language_and_level(self):
        storage.add_attempt("r1", "en", "level-1", 90, "The cat is on the mat.", "cat", "X/one")
        saved = storage.load_scores()[-1]
        self.assertEqual(saved["round_id"], "r1")
        self.assertEqual(saved["language"], "en")
        self.assertEqual(saved["level"], "level-1")
        # Also legacy simple maps to level-1
        storage.add_attempt("r1b", "en", "simple", 80, "Another phrase.", "heard", "X/one")
        saved2 = storage.load_scores()[-1]
        self.assertEqual(saved2["level"], "level-1")

    def test_old_five_argument_add_score_still_works(self):
        storage.add_score(50, "a phrase", "a phrase", "basic", "X/one")
        self.assertEqual(len(storage.load_scores()), 1)

    def test_passing_levels_comes_from_complete_rounds(self):
        for score in (90, 80, 70, 60, 50):
            storage.add_attempt("r2", "en", "level-1", score, f"phrase {score}", "heard", "X/one")
        storage.add_attempt("r3", "en", "level-2", 20, "phrase", "heard", "X/one")
        self.assertEqual(storage.passing_levels("en"), {"level-1"})

    def test_an_old_database_gains_the_new_columns(self):
        previous = os.environ["SPITCH_DATA_DIR"]
        old_dir = tempfile.TemporaryDirectory()
        try:
            os.environ["SPITCH_DATA_DIR"] = old_dir.name
            sqlite3.connect(storage.db_path()).execute(
                """CREATE TABLE scores (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL,
                    score INTEGER NOT NULL, phrase TEXT NOT NULL, heard TEXT NOT NULL,
                    length TEXT NOT NULL, model TEXT NOT NULL)"""
            )
            connection = storage._connect()
            columns = {row[1] for row in connection.execute("PRAGMA table_info(scores)")}
            connection.close()
            self.assertTrue({"round_id", "language", "level"} <= columns)
        finally:
            os.environ["SPITCH_DATA_DIR"] = previous
            old_dir.cleanup()


if __name__ == "__main__":
    unittest.main(verbosity=2)
