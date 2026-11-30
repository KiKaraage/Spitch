#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Headless demo routes: ``SPITCH_DEMO=<screen>`` opens one named screen.

The demo is a launch-time route, not a mode that changes the game. It points
saved data at scratch paths and every state it paints is labelled as a demo;
no demo feedback writes a score. Headless probes can therefore walk every
screen without a microphone, a network or a model download.
"""

from __future__ import annotations

import os
from pathlib import Path

from modes import ModeChoice

# Every screen a player can reach, including the play page's states and the
# two onboarding steps. Unknown values are ignored rather than guessed.
SCREENS = (
    "about",
    "home",
    "onboarding",
    "onboarding-choose",
    "onboarding-ready",
    "start-gate",
    "start-gate-mismatch",
    "start-gate-translate",
    "play",
    "play-listening",
    "play-feedback",
    "play-summary",
    "play-error",
    "records",
    "settings",
    "settings-challenger",
)


def requested() -> str:
    """The requested screen name, or an empty string for none or an unknown."""
    value = os.environ.get("SPITCH_DEMO", "").strip().lower()
    return value if value in SCREENS else ""


def active() -> bool:
    return bool(requested())


def isolate_data() -> None:
    """Keep a demo away from real scores and preferences.

    A probe can override either path itself to seed or inspect data; anything
    it does not override goes to a scratch folder that is not player data.
    """
    if not active():
        return
    if os.environ.get("SPITCH_INSTALLED"):
        cache = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
        base = Path(cache) / "spitch-demo"
    else:
        base = Path(__file__).resolve().parent.parent / ".playground" / "local" / "demo"
    base = base / "session"
    os.environ.setdefault("SPITCH_DATA_DIR", str(base / "data"))
    os.environ.setdefault("SPITCH_PREFS_FILE", str(base / "preferences.json"))


def route(window) -> str:
    """Open the named screen on a freshly built window; returns its name."""
    screen = requested()
    if not screen:
        return ""

    if screen == "about":
        from about import show_about

        show_about(window)
    elif screen.startswith("onboarding"):
        window.stack.set_visible_child(window.onboarding)
        if screen == "onboarding-choose":
            window.onboarding.show_demo("choose")
        elif screen == "onboarding-ready":
            window.onboarding.show_demo("ready")
    elif screen.startswith("start-gate"):
        mode = screen.rsplit("-", 1)[-1]
        window.gate.present(window, demo_mode=mode if mode in ("mismatch", "translate") else None)
    elif screen == "home":
        window.show_home()
    elif screen == "records":
        window._open_records()
    elif screen == "settings":
        window._open_settings()
    elif screen == "settings-challenger":
        window._open_settings()
        window.settings.show_demo("challenger")
    else:
        # play and its four states: the trail lands on play before the state
        # is set, so _show_place cannot suspend the state we just painted.
        window._start_with_choice(ModeChoice())
        window.play.show_demo(screen)
    return screen
