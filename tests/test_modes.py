"""Thorough pure unit tests for game.modes."""

import os
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

DATA_DIR = tempfile.TemporaryDirectory()
os.environ["SPITCH_DATA_DIR"] = DATA_DIR.name

import modes
from modes import (
    MODES,
    MODE_META,
    ModeChoice,
    supports,
    languages_for,
    challengers_for,
    clamp_choice,
    step,
    challenge_target,
    describe,
)
from models import CURATED, DEFAULT_CHALLENGER


AVAILABLE = ("en", "de", "fr", "es", "ja")
TRANSLATED = ("en", "de", "fr")
INSTALLED_ALL = tuple(c.id for c in CURATED) + ("custom",)
INSTALLED_SOME = (CURATED[0].id, CURATED[3].id) if len(CURATED) >= 4 else (CURATED[0].id,)


class ConstantsTests(unittest.TestCase):
    def test_modes_tuple(self):
        self.assertEqual(MODES, ("echo", "mismatch", "translate"))

    def test_mode_meta_shape(self):
        for m in MODES:
            self.assertIn(m, MODE_META)
            self.assertIn("label", MODE_META[m])
            self.assertIn("description", MODE_META[m])
            self.assertEqual(MODE_META[m]["label"], m.capitalize() if m != "mismatch" else "Mismatch" if False else MODE_META[m]["label"])
        self.assertEqual(MODE_META["echo"]["label"], "Echo")
        self.assertEqual(MODE_META["mismatch"]["label"], "Mismatch")
        self.assertEqual(MODE_META["translate"]["label"], "Translate")

    def test_mode_choice_defaults(self):
        c = ModeChoice()
        self.assertEqual(c.mode, "echo")
        self.assertEqual(c.language_a, "en")
        self.assertEqual(c.challenger, "whisper-tiny")


class SupportsTests(unittest.TestCase):
    def test_multilingual_supports_any(self):
        # whisper-tiny is multilingual (language == "")
        self.assertTrue(supports("whisper-tiny", "en"))
        self.assertTrue(supports("whisper-tiny", "de"))
        self.assertTrue(supports("whisper-tiny", "xx"))

    def test_english_only(self):
        # Find an english-only challenger
        en_only = next(c for c in CURATED if c.language == "en")
        self.assertTrue(supports(en_only.id, "en"))
        self.assertFalse(supports(en_only.id, "de"))

    def test_custom_empty_supports_nothing(self):
        self.assertFalse(supports("custom", "en", ""))
        self.assertFalse(supports("custom", "de", ""))

    def test_custom_supports_only_its_language(self):
        self.assertTrue(supports("custom", "de", "de"))
        self.assertFalse(supports("custom", "en", "de"))
        self.assertFalse(supports("custom", "fr", "de"))

    def test_unknown_challenger(self):
        self.assertFalse(supports("unknown-id", "en"))


class LanguagesForTests(unittest.TestCase):
    def test_echo_filters_by_challenger_support(self):
        choice = ModeChoice(mode="echo", language_a="en", challenger="whisper-tiny")
        result = languages_for(choice, AVAILABLE)
        # whisper-tiny multilingual => all available
        self.assertEqual(result, AVAILABLE)

        en_only = next(c for c in CURATED if c.language == "en")
        choice2 = ModeChoice(mode="echo", language_a="en", challenger=en_only.id)
        result2 = languages_for(choice2, AVAILABLE)
        self.assertEqual(result2, ("en",))

        # custom with de byo_language
        choice3 = ModeChoice(mode="echo", challenger="custom", byo_language="de")
        result3 = languages_for(choice3, AVAILABLE)
        self.assertEqual(result3, ("de",))

    def test_mismatch_excludes_supported_and_english(self):
        # Multilingual challenger supports all => mismatch should be empty except English exclusion anyway
        choice = ModeChoice(mode="mismatch", challenger="whisper-tiny", byo_language="")
        result = languages_for(choice, AVAILABLE)
        # whisper-tiny supports all, so none remain; English excluded anyway
        self.assertEqual(result, ())

        # English-only challenger: mismatch = non-en languages not supported
        en_only = next(c for c in CURATED if c.language == "en")
        choice2 = ModeChoice(mode="mismatch", challenger=en_only.id)
        result2 = languages_for(choice2, AVAILABLE)
        # en supports en, so en excluded; plus English always excluded => de,fr,es,ja
        self.assertEqual(result2, ("de", "fr", "es", "ja"))

    def test_mismatch_english_a_excluded_unless_custom_non_en(self):
        en_only = next(c for c in CURATED if c.language == "en")
        # Even with custom challenger being non-en, but choice.challenger is en_only, English still excluded?
        # The rule says English ("en") excluded unless the challenger is "custom" with declared byo_language nonempty and != "en"
        choice = ModeChoice(mode="mismatch", challenger="custom", byo_language="de")
        result = languages_for(choice, AVAILABLE)
        # custom with de supports de, so en not supported, and custom is custom with non-en => en allowed
        self.assertIn("en", result)
        self.assertEqual(result, ("en", "fr", "es", "ja"))

        # custom with en byo_language: English excluded because byo_language == en (not exception)
        choice3 = ModeChoice(mode="mismatch", challenger="custom", byo_language="en")
        result3 = languages_for(choice3, AVAILABLE)
        # custom with en supports en, so en filtered as supported anyway; but even if not, rule excludes en
        self.assertNotIn("en", result3)

    def test_translate_filters(self):
        choice = ModeChoice(mode="translate", language_b="de")
        result = languages_for(choice, AVAILABLE, translated=TRANSLATED)
        # A is any bundled sentence language except B
        self.assertEqual(result, ("en", "fr", "es", "ja"))

        choice2 = ModeChoice(mode="translate", language_b="en")
        result2 = languages_for(choice2, AVAILABLE, translated=TRANSLATED)
        self.assertEqual(result2, ("de", "fr", "es", "ja"))


class ChallengersForTests(unittest.TestCase):
    def test_echo_curated_supporting_a(self):
        choice = ModeChoice(mode="echo", language_a="en")
        result = challengers_for(choice, curated=CURATED)
        # All curated support en? multilingual yes, en-only yes
        self.assertIn("whisper-tiny", result)
        en_only = next(c for c in CURATED if c.language == "en")
        self.assertIn(en_only.id, result)

        choice_de = ModeChoice(mode="echo", language_a="de")
        result_de = challengers_for(choice_de, curated=CURATED)
        # Only multilingual support de
        for cid in result_de:
            self.assertTrue(supports(cid, "de"))
        # English-only should not be included
        self.assertNotIn(en_only.id, result_de)

    def test_echo_include_byo(self):
        choice = ModeChoice(mode="echo", language_a="de", byo_language="de")
        result = challengers_for(choice, curated=CURATED, byo_language="de", include_byo=True)
        self.assertIn("custom", result)

        result_no = challengers_for(choice, curated=CURATED, byo_language="de", include_byo=False)
        self.assertNotIn("custom", result_no)

        # BYO language mismatch: custom does not support A
        result_mismatch = challengers_for(choice, curated=CURATED, byo_language="fr", include_byo=True)
        self.assertNotIn("custom", result_mismatch)

    def test_mismatch_english_refused_for_curated(self):
        choice = ModeChoice(mode="mismatch", language_a="en")
        result = challengers_for(choice, curated=CURATED)
        self.assertEqual(result, ())

    def test_mismatch_english_with_non_en_byo_unlocks_custom(self):
        choice = ModeChoice(mode="mismatch", language_a="en", byo_language="de")
        result = challengers_for(choice, curated=CURATED, byo_language="de", include_byo=True)
        self.assertEqual(result, ("custom",))

        # English BYO does NOT unlock
        choice_en = ModeChoice(mode="mismatch", language_a="en", byo_language="en")
        result_en = challengers_for(choice_en, curated=CURATED, byo_language="en", include_byo=True)
        self.assertEqual(result_en, ())

        # Empty BYO does NOT unlock
        choice_empty = ModeChoice(mode="mismatch", language_a="en", byo_language="")
        result_empty = challengers_for(choice_empty, curated=CURATED, byo_language="", include_byo=True)
        self.assertEqual(result_empty, ())

    def test_mismatch_non_english(self):
        choice = ModeChoice(mode="mismatch", language_a="de")
        result = challengers_for(choice, curated=CURATED)
        # curated NOT supporting de => english-only challengers
        for cid in result:
            self.assertFalse(supports(cid, "de"))
        self.assertTrue(len(result) > 0)

    def test_mismatch_non_english_include_custom_non_en_different(self):
        # lang_a de, byo fr (non-en, different from lang_a) => custom NOT supporting de => should be included
        choice = ModeChoice(mode="mismatch", language_a="de", byo_language="fr")
        result = challengers_for(choice, curated=CURATED, byo_language="fr", include_byo=True)
        self.assertIn("custom", result)

        # lang_a de, byo de => custom supports de => should NOT be included in mismatch
        choice2 = ModeChoice(mode="mismatch", language_a="de", byo_language="de")
        result2 = challengers_for(choice2, curated=CURATED, byo_language="de", include_byo=True)
        self.assertNotIn("custom", result2)

    def test_translate_installed_only(self):
        choice = ModeChoice(mode="translate", language_b="en")
        result = challengers_for(choice, curated=CURATED, installed=INSTALLED_SOME)
        # Only ids in installed that support en
        for cid in result:
            self.assertIn(cid, INSTALLED_SOME)
            self.assertTrue(supports(cid, "en"))

        # If installed contains ids not supporting language_b, filtered out
        choice_de = ModeChoice(mode="translate", language_b="fr")
        result_de = challengers_for(choice_de, curated=CURATED, installed=INSTALLED_SOME)
        # INSTALLED_SOME contains one multilingual and one en-only; only multi supports fr
        for cid in result_de:
            self.assertTrue(supports(cid, "fr"))

    def test_translate_custom_installed(self):
        choice = ModeChoice(mode="translate", language_b="de", byo_language="de")
        result = challengers_for(choice, curated=CURATED, installed=INSTALLED_ALL,
                                 byo_language="de", include_byo=True)
        self.assertIn("custom", result)

        result_no = challengers_for(choice, curated=CURATED, installed=INSTALLED_ALL,
                                    byo_language="de", include_byo=False)
        self.assertNotIn("custom", result_no)

        # Custom not in installed => not included even with include_byo
        result_not_installed = challengers_for(choice, curated=CURATED,
                                               installed=tuple(c.id for c in CURATED),
                                               byo_language="de", include_byo=True)
        self.assertNotIn("custom", result_not_installed)


class ClampChoiceTests(unittest.TestCase):
    def test_invalid_mode_falls_back(self):
        bad = ModeChoice(mode="not-a-mode", language_a="en", language_b="de", challenger="whisper-tiny")
        clamped = clamp_choice(bad, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertIn(clamped.mode, MODES)

    def test_empty_available_never_crashes(self):
        choice = ModeChoice(mode="echo", language_a="xx", challenger="unknown")
        clamped = clamp_choice(choice, (), translated=(), installed=())
        self.assertEqual(clamped.language_a, "en")
        self.assertEqual(clamped.challenger, DEFAULT_CHALLENGER)

    def test_translate_language_b_must_not_equal_a(self):
        choice = ModeChoice(mode="translate", language_a="en", language_b="en", challenger=CURATED[0].id)
        clamped = clamp_choice(choice, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertNotEqual(clamped.language_a, clamped.language_b)
        self.assertIn(clamped.language_b, TRANSLATED)

    def test_translate_clamp_both_languages(self):
        choice = ModeChoice(mode="translate", language_a="xx", language_b="xx", challenger="unknown")
        clamped = clamp_choice(choice, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertIn(clamped.language_a, AVAILABLE)
        self.assertIn(clamped.language_b, TRANSLATED)
        self.assertNotEqual(clamped.language_a, clamped.language_b)

    def test_challenger_clamped_to_allowed(self):
        en_only = next(c for c in CURATED if c.language == "en")
        # language_a de but challenger en-only invalid for echo
        choice = ModeChoice(mode="echo", language_a="de", challenger=en_only.id)
        clamped = clamp_choice(choice, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertTrue(supports(clamped.challenger, clamped.language_a, clamped.byo_language))

    def test_clamp_preserves_valid(self):
        choice = ModeChoice(mode="echo", language_a="de", language_b="en", challenger="whisper-tiny")
        clamped = clamp_choice(choice, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(clamped.language_a, "de")


class StepTests(unittest.TestCase):
    def test_mode_wrap_around_forward(self):
        choice = ModeChoice(mode="echo", language_a="en", language_b="de", challenger="whisper-tiny")
        stepped = step(choice, "mode", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped.mode, "mismatch")
        # Continue wrapping
        stepped2 = step(stepped, "mode", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped2.mode, "translate")
        stepped3 = step(stepped2, "mode", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped3.mode, "echo")

    def test_mode_wrap_around_backward(self):
        choice = ModeChoice(mode="echo", language_a="en", language_b="de", challenger="whisper-tiny")
        stepped = step(choice, "mode", -1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped.mode, "translate")

    def test_language_a_wrap_around(self):
        choice = ModeChoice(mode="translate", language_a="en", language_b="fr", challenger="whisper-tiny")
        # A is any bundled sentence language except B
        langs = languages_for(choice, AVAILABLE, translated=TRANSLATED)
        self.assertEqual(langs, ("en", "de", "es", "ja"))
        stepped = step(choice, "language_a", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped.language_a, "de")
        last = ModeChoice(mode="translate", language_a="ja", language_b="fr", challenger="whisper-tiny")
        wrapped = step(last, "language_a", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(wrapped.language_a, "en")  # wrap
        wrapped_back = step(choice, "language_a", -1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(wrapped_back.language_a, "ja")

    def test_language_b_wrap_around(self):
        choice = ModeChoice(mode="translate", language_a="en", language_b="de", challenger="whisper-tiny")
        # language_b allowed = translated != language_a => de,fr
        stepped = step(choice, "language_b", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped.language_b, "fr")
        stepped2 = step(stepped, "language_b", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped2.language_b, "de")

        stepped_back = step(choice, "language_b", -1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(stepped_back.language_b, "fr")

    def test_challenger_wrap_around(self):
        choice = ModeChoice(mode="echo", language_a="en", language_b="en", challenger=CURATED[0].id)
        # challengers for echo en = all curated supporting en = all
        challs = challengers_for(choice, curated=CURATED, installed=INSTALLED_ALL)
        self.assertTrue(len(challs) >= 2)
        stepped = step(choice, "challenger", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL, include_byo=False)
        self.assertEqual(stepped.challenger, challs[1])
        # wrap
        last_choice = ModeChoice(mode="echo", language_a="en", language_b="en", challenger=challs[-1])
        wrapped = step(last_choice, "challenger", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL, include_byo=False)
        self.assertEqual(wrapped.challenger, challs[0])
        # backward wrap
        wrapped_back = step(choice, "challenger", -1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL, include_byo=False)
        self.assertEqual(wrapped_back.challenger, challs[-1])

    def test_unknown_field_unchanged(self):
        choice = ModeChoice(mode="echo", language_a="en", challenger="whisper-tiny")
        result = step(choice, "unknown", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL)
        self.assertEqual(result, choice)

    def test_step_clamps_remaining(self):
        # Stepping language_a may invalidate challenger
        en_only = next(c for c in CURATED if c.language == "en")
        choice = ModeChoice(mode="echo", language_a="en", challenger=en_only.id)
        # Now step language_a to de (if available) but en_only does not support de, so challenger should be clamped
        # For echo with en_only challenger, languages_for = ("en",) only, so cannot step to de
        # Use multilingual start
        choice2 = ModeChoice(mode="echo", language_a="en", challenger="whisper-tiny")
        # Languages for echo with whisper-tiny = all AVAILABLE, so stepping to de is possible
        stepped = step(choice2, "language_a", 1, AVAILABLE, translated=TRANSLATED, installed=INSTALLED_ALL, include_byo=False)
        # If stepped to de, challenger whisper-tiny still supports de so stays
        self.assertTrue(supports(stepped.challenger, stepped.language_a))


class ChallengeTargetTests(unittest.TestCase):
    def test_echo_returns_text(self):
        @dataclass
        class P:
            text: str
            spelling: str = ""
            translations: dict = None

        phrase = P(text="hello world", spelling="H E L L O")
        choice = ModeChoice(mode="echo")
        self.assertEqual(challenge_target(phrase, choice), "hello world")

    def test_mismatch_returns_spelling_if_present(self):
        @dataclass
        class P:
            text: str
            spelling: str = ""
            translations: dict = None

        phrase = P(text="hello", spelling="H E L L O")
        choice = ModeChoice(mode="mismatch")
        self.assertEqual(challenge_target(phrase, choice), "H E L L O")

        phrase2 = P(text="hello", spelling="")
        self.assertEqual(challenge_target(phrase2, choice), "hello")

    def test_mismatch_missing_spelling_attr(self):
        @dataclass
        class P2:
            text: str

        phrase = P2(text="fallback")
        choice = ModeChoice(mode="mismatch")
        self.assertEqual(challenge_target(phrase, choice), "fallback")

    def test_translate_returns_target_language(self):
        @dataclass
        class P:
            text: str
            translations: dict

        phrase = P(text="hello", translations={"de": "hallo", "en": "hello"})
        choice = ModeChoice(mode="translate", language_b="de")
        self.assertEqual(challenge_target(phrase, choice), "hallo")

    def test_translate_fallback_to_en(self):
        @dataclass
        class P:
            text: str
            translations: dict

        phrase = P(text="hello", translations={"en": "hello English"})
        choice = ModeChoice(mode="translate", language_b="fr")
        self.assertEqual(challenge_target(phrase, choice), "hello English")

    def test_translate_fallback_to_text(self):
        @dataclass
        class P:
            text: str
            translations: dict

        phrase = P(text="original", translations={})
        choice = ModeChoice(mode="translate", language_b="de")
        self.assertEqual(challenge_target(phrase, choice), "original")

    def test_never_crashes_on_missing_attrs(self):
        class Empty:
            pass

        phrase = Empty()
        choice = ModeChoice(mode="echo")
        result = challenge_target(phrase, choice)
        self.assertIsInstance(result, str)

        choice2 = ModeChoice(mode="translate", language_b="de")
        result2 = challenge_target(phrase, choice2)
        self.assertIsInstance(result2, str)

        choice3 = ModeChoice(mode="mismatch")
        result3 = challenge_target(phrase, choice3)
        self.assertIsInstance(result3, str)


class DescribeTests(unittest.TestCase):
    def test_describe_echo(self):
        c = ModeChoice(mode="echo", language_a="de")
        msg = describe(c)
        self.assertIn("Echo", msg)
        self.assertIn("de", msg)

    def test_describe_mismatch(self):
        c = ModeChoice(mode="mismatch", language_a="fr")
        msg = describe(c)
        self.assertIn("Mismatch", msg)
        self.assertIn("fr", msg)

    def test_describe_translate(self):
        c = ModeChoice(mode="translate", language_a="en", language_b="de")
        msg = describe(c)
        self.assertIn("Translate", msg)
        self.assertIn("en", msg)
        self.assertIn("de", msg)


if __name__ == "__main__":
    unittest.main(verbosity=2)
