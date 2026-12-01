"""Bundled sentence banks — Level 1..5 (shorter → longer sentences).

Each language file still uses `[[levels]] id = "level-1" | ... but old ids
(simple/everyday/careful/formal/advanced) are mapped. Higher level = lengthier
sentences, applicable to all modes (Echo, Mismatch, Translate).

Rotation: load_rounds + seen_phrases tracking avoids repeats until all seen.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib  # type: ignore[no-redef]

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "sentences"

# New canonical ids — Level 1..5, higher = longer.
LEVEL_IDS = ("level-1", "level-2", "level-3", "level-4", "level-5")
# Legacy → canonical
LEGACY_LEVEL_MAP = {
    "simple": "level-1",
    "basic": "level-1",
    "everyday": "level-2",
    "careful": "level-3",
    "long": "level-3",
    "formal": "level-4",
    "paragraph": "level-4",
    "advanced": "level-5",
}

# Display labels — localized if needed, default Level N
DEFAULT_LEVEL_LABELS = {
    "level-1": "Level 1",
    "level-2": "Level 2",
    "level-3": "Level 3",
    "level-4": "Level 4",
    "level-5": "Level 5",
}

DEFAULT_LANGUAGE = "en"
DEFAULT_LEVEL = LEVEL_IDS[0]
_CACHE: dict[str, dict] = {}

# How many sentences must be completed at level N to unlock N+1
UNLOCK_AFTER_SENTENCES = 20  # i.e. 4 full rounds of 5


@dataclass(frozen=True)
class Phrase:
    text: str
    language: str
    level: str
    spelling: str = ""
    translations: dict[str, str] = field(default_factory=dict)


def _canonical_level(raw_id: str) -> str:
    rid = raw_id.strip().lower()
    if rid in LEVEL_IDS:
        return rid
    if rid in LEGACY_LEVEL_MAP:
        return LEGACY_LEVEL_MAP[rid]
    # numeric
    if rid in tuple(str(i) for i in range(1, len(LEVEL_IDS) + 1)):
        return f"level-{rid}"
    cleaned = rid.replace(" ", "-")
    if cleaned.startswith("level-") and cleaned[3:].lstrip("-").isdigit():
        n = cleaned[3:].lstrip("-")
        key = f"level-{n}"
        if key in LEVEL_IDS:
            return key
    return rid


def available_languages() -> tuple[str, ...]:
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
    unlock_after = settings.get("unlock_after_sentences") or UNLOCK_AFTER_SENTENCES
    if not isinstance(size, int) or not 1 <= size <= 20:
        raise ValueError(f"{path.name}: round.size must be between 1 and 20")
    if not isinstance(limit, int) or not 30 <= limit <= 60:
        raise ValueError(f"{path.name}: speech is capped between 30s and 60s")
    if not isinstance(pass_score, int) or not 0 <= pass_score <= 100:
        raise ValueError(f"{path.name}: round.pass_score must be between 0 and 100")

    raw_levels = raw.get("levels")
    if not isinstance(raw_levels, list) or len(raw_levels) < 1:
        raise ValueError(f"{path.name}: levels must be a list")

    # Accept both old 5 ids in order and new level-1..5 ids, in any order — sort by canonical.
    # Build lookup first
    by_canon: dict[str, dict] = {}
    for item in raw_levels:
        cid = _canonical_level(item.get("id", ""))
        by_canon[cid] = item

    # Require at least level-1 (or legacy simple) exists; allow missing? For now require all 5 canonical
    # But be lenient: if legacy ids present, map them.
    levels = []
    # If file uses legacy ids exactly, map them; otherwise expect canonical.
    legacy_ids_in_order = ("simple", "everyday", "careful", "formal", "advanced")
    canonical_ids_in_order = list(LEVEL_IDS)
    has_legacy = [item.get("id") for item in raw_levels] == list(legacy_ids_in_order)
    has_canonical = all(cid in by_canon for cid in LEVEL_IDS)

    if has_legacy:
        ordered = [by_canon.get(_canonical_level(lid), next(it for it in raw_levels if it.get("id") == lid))
                   for lid in legacy_ids_in_order]
        # map legacy order to canonical order
        mapped_order = [LEVEL_IDS[i] for i in range(5)]
        for orig, target_id, item in zip(legacy_ids_in_order, mapped_order, ordered):
            # Re-id to canonical
            levels.append((target_id, item))
    elif has_canonical:
        ordered = [by_canon[cid] for cid in LEVEL_IDS]
        levels = [(cid, it) for cid, it in zip(LEVEL_IDS, ordered)]
    else:
        # Allow files that only have subset — sort by canonical order where possible
        for cid in LEVEL_IDS:
            if cid in by_canon:
                levels.append((cid, by_canon[cid]))
        # Also include any legacy that map to missing canon
        for item in raw_levels:
            cid = _canonical_level(item.get("id", ""))
            if cid not in [x[0] for x in levels] and cid in LEVEL_IDS:
                levels.append((cid, item))
        # If still not 5, error
        if len(levels) < len(LEVEL_IDS):
            # Fallback: accept whatever is there if it has at least 5 entries, else error
            if len(raw_levels) >= 1:
                # Map legacy names to canonical for what we have
                levels = [(_canonical_level(item.get("id", f"level-{i+1}")), item)
                          for i, item in enumerate(raw_levels)]

    # Validate each level
    validated_levels = []
    for canon_id, item in levels:
        orig_id = item.get("id", canon_id)
        label, description, phrases = item.get("label"), item.get("description"), item.get("phrases")
        if not isinstance(label, str) or not label.strip():
            # Auto-label as Level N if missing
            try:
                n = int(canon_id.split("-")[1])
                label = f"Level {n}"
            except Exception:
                label = canon_id
        if not isinstance(description, str) or not description.strip():
            description = DEFAULT_LEVEL_LABELS.get(canon_id, canon_id)
        if not isinstance(phrases, list) or len(phrases) < 5:
            raise ValueError(f"{path.name}: {orig_id} needs at least 5 phrases")
        if any(not isinstance(text, str) or not text.strip() for text in phrases):
            raise ValueError(f"{path.name}: {orig_id} has an empty phrase")
        # Duplicate check
        if len(set(phrases)) != len(phrases):
            raise ValueError(f"{path.name}: {orig_id} has duplicate phrases")

        raw_spellings = item.get("spellings")
        spellings: list[str] = []
        if raw_spellings is not None:
            spellings = _validate_string_list("spellings", path.name, str(orig_id), raw_spellings, len(phrases))

        raw_translations = item.get("translations")
        translations: dict[str, list[str]] = {}
        if raw_translations is not None:
            if not isinstance(raw_translations, dict):
                raise ValueError(f"{path.name}: {orig_id} translations must be a table")
            for tcode, tlist in raw_translations.items():
                if not isinstance(tcode, str) or not tcode.strip():
                    raise ValueError(f"{path.name}: {orig_id} translations has empty language code")
                translations[tcode.lower()] = _validate_string_list(
                    f"translations.{tcode}", path.name, str(orig_id), tlist, len(phrases)
                )

        validated_levels.append({
            "id": canon_id,
            "orig_id": orig_id,
            "label": label,
            "description": description,
            "phrases": list(phrases),
            "spellings": spellings,
            "translations": translations,
        })

    # Sort by LEVEL_IDS order
    order_index = {lid: i for i, lid in enumerate(LEVEL_IDS)}
    validated_levels.sort(key=lambda l: order_index.get(l["id"], 999))

    normalised = {
        "language": code,
        "name": raw["name"],
        "round": {
            "size": size,
            "time_limit_seconds": limit,
            "pass_score": pass_score,
            "unlock_after_sentences": int(unlock_after) if isinstance(unlock_after, int) else UNLOCK_AFTER_SENTENCES,
        },
        "levels": validated_levels,
    }
    _CACHE[code] = normalised
    return normalised


def round_settings(code: str = DEFAULT_LANGUAGE) -> dict:
    return dict(load_language(code)["round"])


def unlock_threshold(code: str = DEFAULT_LANGUAGE) -> int:
    return int(load_language(code)["round"].get("unlock_after_sentences", UNLOCK_AFTER_SENTENCES))


def levels(code: str = DEFAULT_LANGUAGE) -> tuple[str, ...]:
    return tuple(level["id"] for level in load_language(code)["levels"])


def level_label(code: str, level_id: str) -> str:
    canon = _canonical_level(level_id)
    for level in load_language(code)["levels"]:
        if _canonical_level(level["id"]) == canon:
            return level["label"]
    return DEFAULT_LEVEL_LABELS.get(canon, level_id)


def language_name(code: str) -> str:
    return load_language(code)["name"]


def phrases(code: str, level_id: str) -> list[str]:
    canon = _canonical_level(level_id)
    for level in load_language(code)["levels"]:
        if _canonical_level(level["id"]) == canon:
            return list(level["phrases"])
    raise ValueError(f"Unknown level {level_id!r} for language {code!r}")


def translation_languages() -> tuple[str, ...]:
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
    canon = _canonical_level(level_id)
    for level in load_language(code)["levels"]:
        if _canonical_level(level["id"]) == canon:
            return level
    raise ValueError(f"Unknown level {level_id!r} for language {code!r}")


def pick_phrases(
    codes,
    level_id: str,
    count: int,
    *,
    previous: str | None = None,
    rng: random.Random | None = None,
    seen: set[str] | None = None,
) -> list[Phrase]:
    codes = tuple(codes) or (DEFAULT_LANGUAGE,)
    canon = _canonical_level(level_id)
    pool: list[Phrase] = []
    for code in codes:
        meta = _level_meta(code, canon)
        phs = meta["phrases"]
        sps = meta.get("spellings", []) or [""] * len(phs)
        if len(sps) != len(phs):
            sps = [""] * len(phs)
        trans = meta.get("translations", {})
        for idx, text in enumerate(phs):
            sp = sps[idx] if idx < len(sps) else ""
            per_trans: dict[str, str] = {}
            for tcode, tlist in trans.items():
                if idx < len(tlist):
                    per_trans[tcode] = tlist[idx]
            # Store with canonical level id
            pool.append(Phrase(text, code, canon, spelling=sp, translations=per_trans))
    if not pool:
        raise ValueError("No bundled phrases for the selected languages")

    chooser = rng or random.Random()
    seen = seen or set()

    unseen = [p for p in pool if p.text not in seen]
    fresh = [p for p in unseen if p.text != previous] or unseen or [
        p for p in pool if p.text != previous
    ] or list(pool)
    chooser.shuffle(fresh)
    chosen = fresh[:count]
    if len(chosen) < count:
        remaining_unseen = [p for p in unseen if p not in chosen]
        chooser.shuffle(remaining_unseen)
        chosen.extend(remaining_unseen[: count - len(chosen)])
        if len(chosen) < count:
            spare = [p for p in pool if p not in chosen]
            chooser.shuffle(spare)
            chosen.extend(spare[: count - len(chosen)])
    return chosen


def _legacy_bank(level_id: str) -> dict:
    canon = _canonical_level(level_id)
    data = load_language(DEFAULT_LANGUAGE)
    # find by canonical
    for lev in data["levels"]:
        if _canonical_level(lev["id"]) == canon:
            level = lev
            break
    else:
        level = data["levels"][0]
    return {"label": level["label"], "hint": level["description"], "phrases": list(level["phrases"])}


BANKS = {level_id: _legacy_bank(level_id) for level_id in LEVEL_IDS}
# Backward compat aliases — map old ids too
for old, new in LEGACY_LEVEL_MAP.items():
    if old not in BANKS and new in BANKS:
        BANKS[old] = BANKS[new]

LENGTHS = LEVEL_IDS


def pick_phrase(length: str, previous: str | None = None) -> str:
    canon = _canonical_level(length)
    choices = BANKS.get(canon, BANKS.get(DEFAULT_LEVEL, {"phrases": []}))["phrases"]
    if len(choices) == 1:
        return choices[0]
    options = [text for text in choices if text != previous] or choices
    return random.choice(options)
