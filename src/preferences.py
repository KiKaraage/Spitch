#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Player settings: chosen challenger and active languages, kept as JSON.

Pure Python so the defaults and a saved file can be checked without GTK. The
file lives beside the scores while running from source, so Preview does not
hot-restart on a Settings change; in a Flatpak it follows XDG config.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from models import DEFAULT_CHALLENGER, challenger_by_id
from paths import in_source_checkout  # noqa: E402

try:
    from modes import MODES as _MODES_TUPLE
except Exception:
    _MODES_TUPLE = ("echo", "mismatch", "translate")


@dataclass
class Preferences:
    challenger: str = DEFAULT_CHALLENGER
    languages: tuple[str, ...] = ("en",)
    byo_repo: str = ""
    byo_files: tuple[str, ...] = field(default_factory=tuple)
    onboarding_done: bool = False
    mode: str = "echo"
    language_a: str = "en"
    language_b: str = "en"
    byo_language: str = ""
    seen_phrases: dict = field(default_factory=dict)  # { "en:simple": [texts...] }
    active_levels: dict = field(default_factory=dict)  # { "en": "simple" }  current level per language/mode
    unlocked: dict = field(default_factory=dict)  # { "en:echo": [level_ids...], "es:echo": [...] }


def prefs_path() -> Path:
    override = os.environ.get("SPITCH_PREFS_FILE")
    if override:
        return Path(override)
    if in_source_checkout():
        project = Path(__file__).resolve().parent.parent
        return project / ".playground" / "local" / "preferences.json"
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / "spitch" / "preferences.json"


def default_preferences() -> Preferences:
    return Preferences()


def load_preferences(path: Path | None = None) -> Preferences:
    """Read saved choices, falling back to honest defaults on a bad file."""
    path = Path(path) if path is not None else prefs_path()
    prefs = default_preferences()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return prefs
    if not isinstance(raw, dict):
        return prefs

    challenger = raw.get("challenger")
    if isinstance(challenger, str) and challenger.strip():
        chosen = challenger.strip()
        if chosen == "custom" or challenger_by_id(chosen) is not None:
            prefs.challenger = chosen

    languages = raw.get("languages")
    if isinstance(languages, list):
        codes = tuple(code for code in languages if isinstance(code, str) and code.strip())
        if codes:
            prefs.languages = codes

    repo = raw.get("byo_repo")
    if isinstance(repo, str):
        prefs.byo_repo = repo.strip()
    files = raw.get("byo_files")
    if isinstance(files, list):
        prefs.byo_files = tuple(name for name in files
                                if isinstance(name, str) and name.strip())

    # Only a real boolean marks setup complete. A missing or malformed flag
    # keeps the default False, so onboarding is shown once.
    done = raw.get("onboarding_done")
    if isinstance(done, bool):
        prefs.onboarding_done = done

    mode_val = raw.get("mode")
    if isinstance(mode_val, str) and mode_val.strip() in _MODES_TUPLE:
        prefs.mode = mode_val.strip()

    la = raw.get("language_a")
    if isinstance(la, str) and la.strip():
        prefs.language_a = la.strip()

    lb = raw.get("language_b")
    if isinstance(lb, str) and lb.strip():
        prefs.language_b = lb.strip()

    byo_lang = raw.get("byo_language")
    if isinstance(byo_lang, str):
        prefs.byo_language = byo_lang.strip()

    sp = raw.get("seen_phrases")
    if isinstance(sp, dict):
        prefs.seen_phrases = {k: list(v) for k, v in sp.items()
                              if isinstance(k, str) and isinstance(v, list)}

    al = raw.get("active_levels")
    if isinstance(al, dict):
        prefs.active_levels = {k: v for k, v in al.items() if isinstance(k, str) and isinstance(v, str)}

    unl = raw.get("unlocked")
    if isinstance(unl, dict):
        prefs.unlocked = {k: list(v) for k, v in unl.items()
                          if isinstance(k, str) and isinstance(v, list)}

    # A custom challenger is only usable if all three of its files were saved.
    if prefs.challenger == "custom":
        from models import sherpa_files
        try:
            sherpa_files(prefs.byo_files)
        except ValueError:
            prefs.challenger = DEFAULT_CHALLENGER
    return prefs


def save_preferences(prefs: Preferences, path: Path | None = None) -> Path:
    path = Path(path) if path is not None else prefs_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "challenger": prefs.challenger,
        "languages": list(prefs.languages),
        "byo_repo": prefs.byo_repo,
        "byo_files": list(prefs.byo_files),
        "onboarding_done": prefs.onboarding_done,
        "mode": prefs.mode,
        "language_a": prefs.language_a,
        "language_b": prefs.language_b,
        "byo_language": prefs.byo_language,
        "seen_phrases": prefs.seen_phrases,
        "active_levels": prefs.active_levels,
        "unlocked": prefs.unlocked,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path
