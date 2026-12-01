"""Generate data/sentences/*.toml from tools/sentences_source/*.json.

The JSON files are the source of truth. Each file describes one language:
round settings and five levels, each with 25 phrases. A non-English phrase
carries a romanised `spelling` and an English `en` translation; English
phrases carry only `text`.

Usage:
  python tools/generate_sentences.py
  python tools/generate_sentences.py --check
  python tools/generate_sentences.py --language de

The generated TOML uses `translations = { en = [` on one line. Python 3.14's
tomllib rejects a newline immediately after the opening brace, so keep that
shape (see .playground/knowledge/toml-inline-table-newline-python314.md).
"""
from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = Path(__file__).resolve().parent / "sentences_source"
DATA_DIR = ROOT / "data" / "sentences"

LEVEL_IDS = ("level-1", "level-2", "level-3", "level-4", "level-5")
EXPECTED_PER_LEVEL = 25
PLACEHOLDER = "variant"


class SourceError(ValueError):
    """A source file is not valid sentence data."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SourceError(message)


def _has_letter(value: str) -> bool:
    return any(ch.isalpha() for ch in value)


def validate_language(data: dict, code: str) -> None:
    _require(isinstance(data, dict), f"{code}: source must be an object")
    _require(data.get("language") == code, f"{code}: language must be {code!r}")
    _require(isinstance(data.get("name"), str) and data["name"].strip(), f"{code}: name is empty")

    settings = data.get("round")
    _require(isinstance(settings, dict), f"{code}: missing round settings")
    size = settings.get("size")
    limit = settings.get("time_limit_seconds")
    pass_score = settings.get("pass_score")
    _require(isinstance(size, int) and 1 <= size <= 20, f"{code}: round.size must be 1..20")
    _require(isinstance(limit, int) and 30 <= limit <= 60, f"{code}: time limit must be 30..60")
    _require(isinstance(pass_score, int) and 0 <= pass_score <= 100, f"{code}: pass_score must be 0..100")
    unlock = settings.get("unlock_after_sentences", 20)
    _require(isinstance(unlock, int) and unlock > 0, f"{code}: unlock_after_sentences must be positive")

    levels = data.get("levels")
    _require(isinstance(levels, list) and len(levels) == len(LEVEL_IDS), f"{code}: need five levels")
    _require([lv.get("id") for lv in levels] == list(LEVEL_IDS), f"{code}: level ids must be level-1..level-5 in order")

    seen: set[str] = set()
    for level in levels:
        lid = level["id"]
        label = level.get("label")
        description = level.get("description")
        _require(isinstance(label, str) and label.strip(), f"{code} {lid}: label is empty")
        _require(isinstance(description, str) and description.strip(), f"{code} {lid}: description is empty")
        phrases = level.get("phrases")
        _require(isinstance(phrases, list) and len(phrases) == EXPECTED_PER_LEVEL,
                 f"{code} {lid}: need {EXPECTED_PER_LEVEL} phrases, got {len(phrases) if isinstance(phrases, list) else 'n/a'}")

        for index, entry in enumerate(phrases, 1):
            where = f"{code} {lid}[{index}]"
            _require(isinstance(entry, dict), f"{where}: phrase must be an object")
            text = entry.get("text")
            _require(isinstance(text, str) and text.strip(), f"{where}: text is empty")
            _require(text not in seen, f"{where}: duplicate text {text!r}")
            seen.add(text)
            _require(PLACEHOLDER not in text.lower(), f"{where}: placeholder text {text!r}")

            if code == "en":
                continue

            spelling = entry.get("spelling")
            _require(isinstance(spelling, str) and spelling.strip(), f"{where}: spelling is empty")
            _require(_has_letter(spelling), f"{where}: spelling has no letters: {spelling!r}")
            _require(PLACEHOLDER not in spelling.lower(), f"{where}: placeholder spelling {spelling!r}")
            english = entry.get("en")
            _require(isinstance(english, str) and english.strip(), f"{where}: en translation is empty")
            _require(PLACEHOLDER not in english.lower(), f"{where}: placeholder en translation {english!r}")


def _fmt_list(values: list[str]) -> str:
    lines = []
    for value in values:
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'  "{escaped}",')
    return "[\n" + "\n".join(lines) + "\n]"


def render_toml(data: dict) -> str:
    code = data["language"]
    settings = data["round"]
    out = [
        f'language = "{code}"',
        f'name = "{data["name"]}"',
        "",
        "[round]",
        f'size = {settings["size"]}',
        f'time_limit_seconds = {settings["time_limit_seconds"]}',
        f'pass_score = {settings["pass_score"]}',
        f'unlock_after_sentences = {settings.get("unlock_after_sentences", 20)}',
        "",
    ]
    for level_index, level in enumerate(data["levels"]):
        out.append("[[levels]]")
        out.append(f'id = "{level["id"]}"')
        out.append(f'label = "{level["label"]}"')
        out.append(f'description = "{level["description"]}"')
        entries = level["phrases"]
        out.append(f"phrases = {_fmt_list([entry['text'] for entry in entries])}")
        if code != "en":
            out.append(f"spellings = {_fmt_list([entry['spelling'] for entry in entries])}")
            out.append(f"translations = {{ en = {_fmt_list([entry['en'] for entry in entries])} }}")
        if level_index < len(data["levels"]) - 1:
            out.append("")
    return "\n".join(out) + "\n"


def load_sources() -> list[tuple[str, dict]]:
    paths = sorted(SOURCE_DIR.glob("*.json"))
    if not paths:
        raise SourceError(f"no source files in {SOURCE_DIR}")
    loaded = []
    for path in paths:
        code = path.stem
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SourceError(f"{path.name}: invalid JSON: {exc}") from exc
        validate_language(data, code)
        loaded.append((code, data))
    return loaded


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify generated TOMLs match the source")
    parser.add_argument("--language", help="only process one language code")
    args = parser.parse_args()

    try:
        sources = load_sources()
    except SourceError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    errors = 0
    for code, data in sources:
        if args.language and code != args.language:
            continue
        rendered = render_toml(data)
        path = DATA_DIR / f"{code}.toml"
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
                print(f"{code}: would change", file=sys.stderr)
                errors += 1
        else:
            path.write_text(rendered, encoding="utf-8")
            print(f"Wrote {path}")
    if args.check and errors:
        print(f"{errors} mismatches", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())