"""Challenge modes for the game dialog.

Pure Python: no GTK and no I/O. The "Choose your challenge" dialog opens on
every game start and remembers the previous choice. Modes are echo, mismatch
and translate. Side switchers wrap around and re-filter the challenger.

Echo: say it as written; the challenger must support your language.
Mismatch: say the spelling when it differs; the challenger must NOT support
your language, except English A is refused for curated ids unless a BYO with a
non-empty non-English code unlocks it.
Translate: say it in another language; challenger must be installed and support
the target.
"""

from __future__ import annotations

from dataclasses import dataclass

try:
    from models import CURATED, DEFAULT_CHALLENGER, challenger_by_id
except ImportError:
    try:
        from src.models import CURATED, DEFAULT_CHALLENGER, challenger_by_id  # type: ignore
    except ImportError:
        CURATED = ()  # type: ignore
        DEFAULT_CHALLENGER = "whisper-tiny"

        def challenger_by_id(_id):  # type: ignore
            return None


MODES = ("echo", "mismatch", "translate")

MODE_META = {
    "echo": {
        "label": "Echo",
        "description": "Say the sentence as written and be scored on clarity.",
    },
    "mismatch": {
        "label": "Mismatch",
        "description": "Say the spelling when it differs and be scored on the letters.",
    },
    "translate": {
        "label": "Translate",
        "description": "Say the sentence in the target language and be scored on clarity.",
    },
}


@dataclass(frozen=True)
class ModeChoice:
    mode: str = "echo"
    language_a: str = "en"
    language_b: str = "en"
    challenger: str = "whisper-tiny"
    byo_language: str = ""


def _supports_direct(challenger_id: str, language: str, byo_language: str = "") -> bool:
    if not language:
        return False
    if challenger_id == "custom":
        if not byo_language:
            return False
        return byo_language == language
    item = challenger_by_id(challenger_id)
    if item is None:
        return False
    if item.language:
        return item.language == language
    return True


def supports(challenger_id: str, language: str, byo_language: str = "") -> bool:
    """Whether challenger supports language.

    For curated: .language nonempty => only that code; empty => any code.
    For custom/BYO: supports only byo_language; empty byo_language supports nothing.
    """
    return _supports_direct(challenger_id, language, byo_language)


def _byo_declared_non_en(byo_language: str) -> bool:
    return bool(byo_language) and byo_language != "en"


def languages_for(choice, available: tuple[str, ...], *, translated: tuple[str, ...] = ()) -> tuple[str, ...]:
    """Allowed language_a codes for the current choice.

    echo: codes in available supported by choice.challenger.
    mismatch: codes in available NOT supported, BUT English ("en") excluded
              unless challenger is "custom" with declared non-en byo_language.
    translate: codes in available that are in translated and != choice.language_b.
              For translate, A is any bundled bank except B — Whisper stays
              usable with any A because it supports every B target.
    """
    available = tuple(available) if available else ()
    mode = getattr(choice, "mode", "echo")
    challenger_id = getattr(choice, "challenger", DEFAULT_CHALLENGER)
    byo_lang = getattr(choice, "byo_language", "")

    if mode == "echo":
        sup = tuple(c for c in available if supports(challenger_id, c, byo_lang))
        # If challenger supports nothing (e.g. BYO with empty byo_language),
        # fall back to all available so arrows stay usable — clamp will fix challenger next.
        return sup if sup else tuple(available)

    if mode == "mismatch":
        is_custom_unlock = challenger_id == "custom" and _byo_declared_non_en(byo_lang)
        out: list[str] = []
        for code in available:
            if supports(challenger_id, code, byo_lang):
                continue
            if code == "en" and not is_custom_unlock:
                continue
            out.append(code)
        # Auto-switch: English (and any supported language) is excluded from
        # the list rather than disabling the arrow button. If exclusion empties
        # the list, return empty so clamp picks a challenger that makes room.
        return tuple(out)

    if mode == "translate":
        # A is the shown sentence's language: any bundled bank except B.
        # Only B is constrained by available translations and installed models.
        # Whisper supports every B, so with Whisper all translation languages stay choosable.
        lang_b = getattr(choice, "language_b", "en")
        return tuple(c for c in available if c != lang_b)

    return tuple(available)


def challengers_for(
    choice,
    *,
    curated=CURATED,
    installed: tuple[str, ...] = (),
    byo_language: str = "",
    include_byo: bool = False,
) -> tuple[str, ...]:
    """Allowed challenger ids for the current choice."""
    # Effective BYO: explicit param if provided else choice.byo_language
    eff_byo = byo_language if byo_language else getattr(choice, "byo_language", "")
    mode = getattr(choice, "mode", "echo")
    lang_a = getattr(choice, "language_a", "en")
    lang_b = getattr(choice, "language_b", "en")
    curated_ids = tuple(c.id for c in curated) if curated else ()

    if mode == "echo":
        out = [cid for cid in curated_ids if supports(cid, lang_a, eff_byo)]
        if include_byo and eff_byo and supports("custom", lang_a, eff_byo):
            out.append("custom")
        return tuple(out)

    if mode == "mismatch":
        if lang_a == "en":
            # English A refused for all curated ids; only non-en BYO custom allowed
            if include_byo and _byo_declared_non_en(eff_byo):
                return ("custom",)
            return ()
        # Non-English A: curated NOT supporting A
        out = [cid for cid in curated_ids if not supports(cid, lang_a, eff_byo)]
        if include_byo and _byo_declared_non_en(eff_byo):
            # custom qualifies only when it does NOT support lang_a, i.e. eff_byo != lang_a
            if eff_byo != lang_a:
                out.append("custom")
        return tuple(out)

    if mode == "translate":
        installed_set = set(installed) if installed else set()
        out = [cid for cid in curated_ids if cid in installed_set and supports(cid, lang_b, eff_byo)]
        if "custom" in installed_set and include_byo and eff_byo and supports("custom", lang_b, eff_byo):
            if "custom" not in out:
                out.append("custom")
        # Also handle custom not in curated but in installed
        if "custom" not in curated_ids and "custom" in installed_set and include_byo and eff_byo and supports("custom", lang_b, eff_byo):
            if "custom" not in out:
                out.append("custom")
        return tuple(out)

    return tuple(curated_ids)


def clamp_choice(choice, available, *, translated=(), installed=()) -> ModeChoice:
    """Keep a saved choice legal for its mode; never crash on empty lists.

    Translate has two different constraints: A is any bundled sentence
    language, B must have stored translations and an installed challenger.
    The other modes constrain A and the challenger against each other.
    """
    available = tuple(available) or ("en",)
    translated_t = tuple(translated)
    installed_t = tuple(installed)
    mode = getattr(choice, "mode", "echo")
    if mode not in MODES:
        mode = MODES[0]
    byo_lang = getattr(choice, "byo_language", "") or ""
    lang_a = getattr(choice, "language_a", "en") or "en"
    lang_b = getattr(choice, "language_b", "en") or "en"
    challenger = getattr(choice, "challenger", DEFAULT_CHALLENGER) or DEFAULT_CHALLENGER

    if mode == "translate":
        allowed_b = tuple(c for c in translated_t if c != lang_a)
        if allowed_b:
            if lang_b not in allowed_b:
                lang_b = allowed_b[0]
        elif translated_t:
            lang_b = translated_t[0]
        else:
            lang_b = "en"
        allowed_a = tuple(c for c in available if c != lang_b)
        if lang_a not in allowed_a:
            lang_a = allowed_a[0] if allowed_a else available[0]
        if lang_a == lang_b:
            alternate = next((c for c in available if c != lang_b), None)
            if alternate:
                lang_a = alternate
    else:
        # Echo / Mismatch: find a (language, challenger) pair that works.
        # The old logic fell back to "en" even when languages_for() was empty
        # (e.g. Echo→Mismatch with whisper-tiny where en is excluded), leaving
        # an illegal choice. Now we search available languages for one that
        # yields at least one challenger.
        temp = ModeChoice(mode=mode, language_a=lang_a, language_b=lang_b,
                          challenger=challenger, byo_language=byo_lang)
        allowed_a = languages_for(temp, available, translated=translated_t)
        if lang_a not in allowed_a or not allowed_a:
            # Prefer keeping current language if it can work with *some* challenger
            found = None
            # First: try current lang_a with any challenger
            for cand_lang in (lang_a,) + tuple(c for c in available if c != lang_a):
                t = ModeChoice(mode=mode, language_a=cand_lang, language_b=lang_b,
                               challenger=challenger, byo_language=byo_lang)
                la = languages_for(t, available, translated=translated_t)
                if cand_lang not in la:
                    continue
                ch = challengers_for(t, curated=CURATED, installed=installed_t,
                                     byo_language=byo_lang, include_byo=True)
                if ch:
                    found = cand_lang
                    break
            if found is not None:
                lang_a = found
            else:
                # No language works with any challenger using current
                # challenger filtering; fall back to first allowed or first available.
                if allowed_a:
                    lang_a = allowed_a[0]
                else:
                    # Search any language that gives any challenger at all
                    for cand in available:
                        tt = ModeChoice(mode=mode, language_a=cand, language_b=lang_b,
                                        challenger=challenger, byo_language=byo_lang)
                        if challengers_for(tt, curated=CURATED, installed=installed_t,
                                           byo_language=byo_lang, include_byo=True):
                            lang_a = cand
                            break
                    else:
                        lang_a = available[0] if available else "en"

    temp = ModeChoice(mode=mode, language_a=lang_a, language_b=lang_b,
                      challenger=challenger, byo_language=byo_lang)
    allowed_challengers = challengers_for(
        temp, curated=CURATED, installed=installed_t,
        byo_language=byo_lang, include_byo=True)
    if challenger not in allowed_challengers:
        if allowed_challengers:
            challenger = allowed_challengers[0]
        else:
            # No challenger for this lang_a — try other languages
            for cand in available:
                tt = ModeChoice(mode=mode, language_a=cand, language_b=lang_b,
                                challenger=challenger, byo_language=byo_lang)
                ch = challengers_for(tt, curated=CURATED, installed=installed_t,
                                     byo_language=byo_lang, include_byo=True)
                if ch:
                    lang_a = cand
                    challenger = ch[0]
                    break
            else:
                challenger = DEFAULT_CHALLENGER
    return ModeChoice(mode=mode, language_a=lang_a, language_b=lang_b,
                      challenger=challenger, byo_language=byo_lang)


def step(choice, field: str, direction: int, available, *, translated=(), installed=(), include_byo=False, byo_language="") -> ModeChoice:
    """Cycle one field with wrap-around, then clamp remaining fields."""
    if field not in ("mode", "language_a", "language_b", "challenger"):
        return choice

    available = tuple(available) if available else ()
    translated_t = tuple(translated) if translated else ()
    installed_t = tuple(installed) if installed else ()
    eff_byo = byo_language if byo_language else getattr(choice, "byo_language", "")

    if field == "mode":
        allowed = MODES
        current = getattr(choice, "mode", MODES[0])
    elif field == "language_a":
        allowed = languages_for(choice, available, translated=translated_t)
        current = getattr(choice, "language_a", "en")
    elif field == "language_b":
        if getattr(choice, "mode", "echo") == "translate":
            # B must be a translation target and have an installed challenger that supports it.
            # With Whisper installed this is effectively all translated languages except A.
            installed_set = set(installed_t) if installed_t else set()
            # If no challenger installed yet, allow any translated != A so user can still step.
            if installed_set:
                allowed = tuple(
                    c for c in translated_t
                    if c != getattr(choice, "language_a", "en")
                    and any(supports(cid, c, eff_byo) for cid in installed_set)
                )
            else:
                allowed = tuple(c for c in translated_t if c != getattr(choice, "language_a", "en"))
            if not allowed:
                # No challenger supports any B yet — let clamp handle it, keep arrows usable.
                allowed = tuple(c for c in translated_t if c != getattr(choice, "language_a", "en")) or translated_t or (getattr(choice, "language_b", "en"),)
        else:
            allowed = translated_t if translated_t else (getattr(choice, "language_b", "en"),)
        current = getattr(choice, "language_b", "en")
    else:  # challenger
        allowed = challengers_for(choice, curated=CURATED, installed=installed_t,
                                  byo_language=eff_byo, include_byo=include_byo)
        current = getattr(choice, "challenger", DEFAULT_CHALLENGER)

    if not allowed:
        return clamp_choice(choice, available, translated=translated_t, installed=installed_t)

    try:
        idx = allowed.index(current)
    except ValueError:
        idx = 0

    if direction != 0:
        idx = (idx + direction) % len(allowed)

    new_val = allowed[idx]

    if field == "mode":
        new_choice = ModeChoice(mode=new_val, language_a=choice.language_a,
                                language_b=choice.language_b, challenger=choice.challenger,
                                byo_language=choice.byo_language)
    elif field == "language_a":
        new_choice = ModeChoice(mode=choice.mode, language_a=new_val,
                                language_b=choice.language_b, challenger=choice.challenger,
                                byo_language=choice.byo_language)
    elif field == "language_b":
        new_choice = ModeChoice(mode=choice.mode, language_a=choice.language_a,
                                language_b=new_val, challenger=choice.challenger,
                                byo_language=choice.byo_language)
    else:
        new_choice = ModeChoice(mode=choice.mode, language_a=choice.language_a,
                                language_b=choice.language_b, challenger=new_val,
                                byo_language=choice.byo_language)

    clamped = clamp_choice(new_choice, available, translated=translated_t, installed=installed_t)

    if field == "challenger":
        allowed_after = challengers_for(clamped, curated=CURATED, installed=installed_t,
                                        byo_language=eff_byo, include_byo=include_byo)
        if new_val in allowed_after:
            clamped = ModeChoice(mode=clamped.mode, language_a=clamped.language_a,
                                 language_b=clamped.language_b, challenger=new_val,
                                 byo_language=clamped.byo_language)
    return clamped


def challenge_target(phrase, choice) -> str:
    """Pick the text to show for a phrase given the mode."""
    mode = getattr(choice, "mode", "echo") if choice is not None else "echo"
    try:
        if mode == "mismatch":
            spelling = getattr(phrase, "spelling", None)
            if isinstance(spelling, str) and spelling.strip():
                return spelling
            text = getattr(phrase, "text", None)
            return text if isinstance(text, str) else ""
        if mode == "translate":
            lang_b = getattr(choice, "language_b", "en") if choice is not None else "en"
            translations = getattr(phrase, "translations", None)
            if isinstance(translations, dict):
                val = translations.get(lang_b)
                if isinstance(val, str) and val.strip():
                    return val
                en_val = translations.get("en")
                if isinstance(en_val, str) and en_val.strip():
                    return en_val
            text = getattr(phrase, "text", None)
            return text if isinstance(text, str) else ""
        text = getattr(phrase, "text", None)
        return text if isinstance(text, str) else ""
    except Exception:
        try:
            t = getattr(phrase, "text", "")
            return t if isinstance(t, str) else ""
        except Exception:
            return ""


def describe(choice) -> str:
    """One plain sentence naming mode and languages, for dialog live description."""
    mode = getattr(choice, "mode", "echo")
    lang_a = getattr(choice, "language_a", "en")
    lang_b = getattr(choice, "language_b", "en")
    meta = MODE_META.get(mode, {})
    label = meta.get("label", mode.capitalize())
    if mode == "translate":
        return f"{label}: say {lang_a} sentences in {lang_b}."
    if mode == "mismatch":
        return f"{label}: say {lang_a} spellings with a challenger that does not know {lang_a}."
    return f"{label}: say {lang_a} sentences."
