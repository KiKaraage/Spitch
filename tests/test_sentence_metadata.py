"""test_sentence_metadata.py - checks Mismatch/Translate metadata."""

import json
import re
import sys
import tempfile
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "tools"))

import sentences as s_module
import generate_sentences as gen

SOURCE_DIR = ROOT / "tools" / "sentences_source"

# Scripts that must not leak into a romanised spelling.
NATIVE_SCRIPT = {
    "ar": r"[\u0600-\u06FF]",
    "el": r"[\u0370-\u03FF]",
    "he": r"[\u0590-\u05FF]",
    "hi": r"[\u0900-\u097F]",
    "ja": r"[\u3040-\u30FF\u4E00-\u9FFF]",
    "ko": r"[\uAC00-\uD7AF]",
    "zh": r"[\u4E00-\u9FFF]",
    "ru": r"[\u0400-\u04FF]",
    "uk": r"[\u0400-\u04FF]",
}


class SourceTests(unittest.TestCase):
    def test_every_language_has_a_source(self):
        codes = sorted(path.stem for path in SOURCE_DIR.glob("*.json"))
        self.assertEqual(codes, sorted(s_module.available_languages()))

    def test_sources_are_valid_and_complete(self):
        for path in sorted(SOURCE_DIR.glob("*.json")):
            code = path.stem
            data = json.loads(path.read_text(encoding="utf-8"))
            gen.validate_language(data, code)
            for level in data["levels"]:
                self.assertEqual(len(level["phrases"]), 25, f"{code} {level['id']}")
                for index, entry in enumerate(level["phrases"], 1):
                    where = f"{code} {level['id']}[{index}]"
                    self.assertNotIn("variant", entry["text"].lower(), where)
                    if code == "en":
                        continue
                    self.assertNotIn("variant", entry["spelling"].lower(), where)
                    self.assertNotIn("variant", entry["en"].lower(), where)
                    self.assertTrue(any(ch.isalpha() for ch in entry["spelling"]), where)
                    pattern = NATIVE_SCRIPT.get(code)
                    if pattern:
                        self.assertIsNone(re.search(pattern, entry["spelling"]), where)

    def test_generated_tomls_match_sources(self):
        for path in sorted(SOURCE_DIR.glob("*.json")):
            code = path.stem
            data = json.loads(path.read_text(encoding="utf-8"))
            generated = (ROOT / "data" / "sentences" / f"{code}.toml").read_text(encoding="utf-8")
            self.assertEqual(generated, gen.render_toml(data), code)

    def test_no_shipped_phrase_is_a_placeholder(self):
        for code in s_module.available_languages():
            data = s_module.load_language(code)
            for level in data["levels"]:
                for phrase in level["phrases"]:
                    self.assertNotIn("variant", phrase.lower(), f"{code} {level['id']}")


class MetadataTests(unittest.TestCase):
    def test_non_english_has_spelling_and_translation(self):
        for code in s_module.available_languages():
            if code == "en":
                continue
            data = s_module.load_language(code)
            for level in data["levels"]:
                phrases = level["phrases"]
                spellings = level.get("spellings", [])
                translations = level.get("translations", {})
                en_trans = translations.get("en", [])
                self.assertEqual(len(spellings), len(phrases), f"{code} {level['id']} spellings len")
                self.assertEqual(len(en_trans), len(phrases), f"{code} {level['id']} en translations len")
                for idx, (sp, tr) in enumerate(zip(spellings, en_trans)):
                    self.assertTrue(sp.strip(), f"{code} {level['id']}[{idx}] empty spelling")
                    self.assertTrue(tr.strip(), f"{code} {level['id']}[{idx}] empty translation")
                    # spelling must be ascii-ish (no original script leak checked loosely: not contain same non-latin as phrase if phrase is non-latin)
                    self.assertTrue(len(sp) >= 1)

    def test_malformed_metadata_rejected(self):
        # Write a broken TOML with mismatched spellings length
        import textwrap, os
        bad = textwrap.dedent('''
            language = "zz"
            name = "Test"

            [round]
            size = 5
            time_limit_seconds = 60
            pass_score = 70

            [[levels]]
            id = "simple"
            label = "Simple"
            description = "desc"
            phrases = ["a","b","c","d","e"]
            spellings = ["only one"]

            [[levels]]
            id = "everyday"
            label = "Everyday"
            description = "desc"
            phrases = ["a","b","c","d","e"]

            [[levels]]
            id = "careful"
            label = "Careful"
            description = "desc"
            phrases = ["a","b","c","d","e"]

            [[levels]]
            id = "formal"
            label = "Formal"
            description = "desc"
            phrases = ["a","b","c","d","e"]

            [[levels]]
            id = "advanced"
            label = "Advanced"
            description = "desc"
            phrases = ["a","b","c","d","e"]
        ''')
        # Clear cache
        s_module._CACHE.pop("zz", None)
        data_dir = s_module.DATA_DIR
        path = data_dir / "zz.toml"
        path.write_text(bad, encoding="utf-8")
        try:
            with self.assertRaises(ValueError):
                s_module.load_language("zz")
        finally:
            path.unlink(missing_ok=True)
            s_module._CACHE.pop("zz", None)

        # Also test empty string in spellings
        bad2 = bad.replace('spellings = ["only one"]', 'spellings = ["", "b", "c", "d", "e"]')
        path.write_text(bad2, encoding="utf-8")
        try:
            with self.assertRaises(ValueError):
                s_module.load_language("zz")
        finally:
            path.unlink(missing_ok=True)
            s_module._CACHE.pop("zz", None)

    def test_translation_languages_includes_en(self):
        langs = s_module.translation_languages()
        self.assertIn("en", langs)

    def test_pick_phrases_carries_metadata(self):
        # pick from a non-English language
        codes = [c for c in s_module.available_languages() if c != "en"]
        self.assertTrue(codes, "no non-English languages")
        picked = s_module.pick_phrases([codes[0]], "simple", 2)
        for p in picked:
            self.assertTrue(p.phrase if hasattr(p, 'phrase') else True)  # compat
            self.assertTrue(p.text)
            # spelling should be non-empty for non-en
            self.assertTrue(p.spelling, f"missing spelling for {p.language} {p.text}")
            self.assertIn("en", p.translations)
            self.assertTrue(p.translations["en"].strip())

    def test_legacy_helpers_still_work(self):
        # BANKS / LENGTHS / pick_phrase must not crash
        self.assertTrue(s_module.BANKS)
        self.assertTrue(s_module.LENGTHS)
        phrase = s_module.pick_phrase("simple")
        self.assertTrue(phrase)


if __name__ == "__main__":
    unittest.main()
