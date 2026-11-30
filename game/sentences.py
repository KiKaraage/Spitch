"""Bundled sentence banks, one declarative TOML file per language.

Each file holds the language's round settings and five levels that get harder
from simple words to precise wording. The loader is pure Python (``tomllib``)
and keeps a small cache, so adding a language means adding one data file.

Some language files also carry Mismatch/Translate metadata:
- spellings: romanised / spoken Latin form aligned with phrases (for scoring non-English prompts)
- translations: mapping like { en = [...] } aligned with phrases
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python older than 3.11
    import tomli as tomllib  # type: ignore[no-redef]

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sentences"
LEVEL_IDS = ("simple", "everyday", "careful", "formal", "advanced")
DEFAULT_LANGUAGE = "en"
DEFAULT_LEVEL = LEVEL_IDS[0]
_CACHE: dict[str, dict] = {}


@dataclass(frozen=True)
class Phrase:
    """One bundled sentence and the language/level it came from."""

    text: str
    language: str
    level: str
    spelling: str = ""
    translations: dict[str, str] = field(default_factory=dict)


def available_languages() -> tuple[str, ...]:
    """The language codes that have a sentence file."""
    if not DATA_DIR.is_dir():
        return ()
    return tuple(sorted(path.stem for path in DATA_DIR.glob("*.toml")))


def _validate_string_list(name: str, file_name: str, level_id: str, values, expected_len: int) -> list[str]:
    if not isinstance(values, list):
        raise ValueError(f"{file_name}: {level_id} {name} must be a list")
    if len(values) != expected_len:
        raise ValueError(f"{file_name}: {level_id} {name} must have {expected_len} items, got {len(values)}")
    for item in values:
        if not isinstance(item, str) or not item.strip():
            raise ValueError(f"{file_name}: {level_id} {name} has an empty string")
    return list(values)


def load_language(code: str = DEFAULT_LANGUAGE) -> dict:
    """Read and validate one language file, caching the result."""
    code = (code or DEFAULT_LANGUAGE).lower()
    if code in _CACHE:
        return _CACHE[code]

    path = DATA_DIR / f"{code}.toml"
    if not path.is_file():
        raise ValueError(f"No sentence file for language {code!r} at {path}")

    with path.open("rb") as handle:
        raw = tomllib.load(handle)

    if raw.get("language") != code:
        raise ValueError(f"{path.name}: language must be {code!r}")
    if not isinstance(raw.get("name"), str) or not raw["name"].strip():
        raise ValueError(f"{path.name}: name must be a non-empty string")

    settings = raw.get("round")
    if not isinstance(settings, dict):
        raise ValueError(f"{path.name}: missing [round] settings")
    size = settings.get("size")
    limit = settings.get("time_limit_seconds")
    pass_score = settings.get("pass_score")
    if not isinstance(size, int) or not 1 <= size <= 20:
        raise ValueError(f"{path.name}: round.size must be between 1 and 20")
    if not isinstance(limit, int) or not 30 <= limit <= 60:
        raise ValueError(f"{path.name}: speech is capped between 30s and 60s")
    if not isinstance(pass_score, int) or not 0 <= pass_score <= 100:
        raise ValueError(f"{path.name}: round.pass_score must be between 0 and 100")

    raw_levels = raw.get("levels")
    if not isinstance(raw_levels, list) or [item.get("id") for item in raw_levels] != list(LEVEL_IDS):
        raise ValueError(f"{path.name}: levels must be {list(LEVEL_IDS)} in order")

    levels = []
    for item in raw_levels:
        label, description, phrases = item.get("label"), item.get("description"), item.get("phrases")
        if not isinstance(label, str) or not label.strip():
            raise ValueError(f"{path.name}: {item['id']} needs a label")
        if not isinstance(description, str) or not description.strip():
            raise ValueError(f"{path.name}: {item['id']} needs a description")
        if not isinstance(phrases, list) or len(phrases) < 5:
            raise ValueError(f"{path.name}: {item['id']} needs at least 5 phrases")
        if any(not isinstance(text, str) or not text.strip() for text in phrases):
            raise ValueError(f"{path.name}: {item['id']} has an empty phrase")
        if len(set(phrases)) != len(phrases):
            raise ValueError(f"{path.name}: {item['id']} has duplicate phrases")

        # Optional spellings aligned with phrases
        raw_spellings = item.get("spellings")
        spellings: list[str] = []
        if raw_spellings is not None:
            spellings = _validate_string_list("spellings", path.name, item["id"], raw_spellings, len(phrases))

        # Optional translations mapping code -> list aligned with phrases
        raw_translations = item.get("translations")
        translations: dict[str, list[str]] = {}
        if raw_translations is not None:
            if not isinstance(raw_translations, dict):
                raise ValueError(f"{path.name}: {item['id']} translations must be a table")
            for tcode, tlist in raw_translations.items():
                if not isinstance(tcode, str) or not tcode.strip():
                    raise ValueError(f"{path.name}: {item['id']} translations has empty language code")
                translations[tcode.lower()] = _validate_string_list(
                    f"translations.{tcode}", path.name, item["id"], tlist, len(phrases)
                )

        levels.append({
            "id": item["id"],
            "label": label,
            "description": description,
            "phrases": list(phrases),
            "spellings": spellings,
            "translations": translations,
        })

    normalised = {
        "language": code,
        "name": raw["name"],
        "round": {"size": size, "time_limit_seconds": limit, "pass_score": pass_score},
        "levels": levels,
    }
    _CACHE[code] = normalised
    return normalised


def round_settings(code: str = DEFAULT_LANGUAGE) -> dict:
    """The size, speech cap and pass score for one language."""
    return dict(load_language(code)["round"])


def levels(code: str = DEFAULT_LANGUAGE) -> tuple[str, ...]:
    return tuple(level["id"] for level in load_language(code)["levels"])


def level_label(code: str, level_id: str) -> str:
    for level in load_language(code)["levels"]:
        if level["id"] == level_id:
            return level["label"]
    return level_id


def language_name(code: str) -> str:
    return load_language(code)["name"]


def phrases(code: str, level_id: str) -> list[str]:
    for level in load_language(code)["levels"]:
        if level["id"] == level_id:
            return list(level["phrases"])
    raise ValueError(f"Unknown level {level_id!r} for language {code!r}")


def translation_languages() -> tuple[str, ...]:
    """Return language codes that appear in any translations table (e.g. 'en')."""
    codes: set[str] = set()
    for lang_code in available_languages():
        try:
            data = load_language(lang_code)
        except ValueError:
            continue
        for level in data["levels"]:
            for tcode in level.get("translations", {}):
                codes.add(tcode)
    return tuple(sorted(codes))


def _level_meta(code: str, level_id: str) -> dict:
    for level in load_language(code)["levels"]:
        if level["id"] == level_id:
            return level
    raise ValueError(f"Unknown level {level_id!r} for language {code!r}")


def pick_phrases(
    codes,
    level_id: str,
    count: int,
    *,
    previous: str | None = None,
    rng: random.Random | None = None,
) -> list[Phrase]:
    """Pick distinct bundled phrases across the active languages."""
    codes = tuple(codes) or (DEFAULT_LANGUAGE,)
    if level_id not in LEVEL_IDS:
        raise ValueError(f"Unknown level {level_id!r}")
    pool: list[Phrase] = []
    for code in codes:
        meta = _level_meta(code, level_id)
        phs = meta["phrases"]
        sps = meta.get("spellings", []) or [""] * len(phs)
        # ensure length
        if len(sps) != len(phs):
            sps = [""] * len(phs)
        trans = meta.get("translations", {})
        for idx, text in enumerate(phs):
            sp = sps[idx] if idx < len(sps) else ""
            # Build per-phrase translations dict
            per_trans: dict[str, str] = {}
            for tcode, tlist in trans.items():
                if idx < len(tlist):
                    per_trans[tcode] = tlist[idx]
            pool.append(Phrase(text, code, level_id, spelling=sp, translations=per_trans))
    if not pool:
        raise ValueError("No bundled phrases for the selected languages")

    chooser = rng or random.Random()
    fresh = [phrase for phrase in pool if phrase.text != previous] or list(pool)
    chooser.shuffle(fresh)
    chosen = fresh[:count]
    if len(chosen) < count:
        spare = [phrase for phrase in pool if phrase not in chosen]
        chooser.shuffle(spare)
        chosen.extend(spare[: count - len(chosen)])
    return chosen


def _legacy_bank(level_id: str) -> dict:
    """The old BANKS shape, so Home and the parked app keep working."""
    data = load_language(DEFAULT_LANGUAGE)
    level = next(item for item in data["levels"] if item["id"] == level_id)
    return {"label": level["label"], "hint": level["description"], "phrases": list(level["phrases"])}


BANKS = {level_id: _legacy_bank(level_id) for level_id in LEVEL_IDS}
# Scores saved before levels were renamed still use these three bank ids.
BANKS.update({
    "basic": BANKS["simple"],
    "long": BANKS["careful"],
    "paragraph": BANKS["formal"],
})
LENGTHS = LEVEL_IDS


def pick_phrase(length: str, previous: str | None = None) -> str:
    """Pick one phrase from a bank, avoiding an immediate repeat."""
    choices = BANKS.get(length, BANKS[DEFAULT_LEVEL])["phrases"]
    if len(choices) == 1:
        return choices[0]
    options = [text for text in choices if text != previous] or choices
    return random.choice(options)
