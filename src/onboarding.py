#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""First-run setup: a welcome, the challenger dialog, then Start playing.

This page is not a trail step. main.py shows it on top of the stack when the
saved ``onboarding_done`` flag is False, and leaves it only from the Start
playing button. The chooser is the same ChallengerDialog Settings uses, so a
download can only start from an explicit press inside that dialog.

A dialog close is not a session end: the same callback can run more than once,
including just before a nested delete confirm. It only refreshes the two state
labels here. Completing setup and navigating Home live in _start alone.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    TypeLabel,
)

from challenger import ChallengerDialog  # noqa: E402
from downloads import installed_size  # noqa: E402
from models import challenger_by_id, files_for, is_installed, size_label  # noqa: E402
from preferences import load_preferences, save_preferences  # noqa: E402
from ui import CONTENT_MAX_WIDTH, PAGE_MARGIN, Page  # noqa: E402

CUSTOM = "custom"


class OnboardingView(Page):
    """A plain page in the island, composed from LumaUI parts only."""

    def __init__(self, host, on_start) -> None:
        super().__init__()
        self.host = host
        self.on_start = on_start

        # The same scroll-and-clamp shape as Settings: a phone scrolls, a
        # tablet or desktop stops the words at Luma's 720 measure.
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.content, f"set_margin_{side}")(PAGE_MARGIN)
        self.clamp = Adw.Clamp(maximum_size=CONTENT_MAX_WIDTH,
                               tightening_threshold=CONTENT_MAX_WIDTH)
        self.clamp.set_child(self.content)
        scroll.set_child(self.clamp)
        self.append(scroll)

        self.content.append(TypeLabel("Welcome to Spitch", role="title-1"))
        self.content.append(TypeLabel(
            "Spitch is a small game for a clearer voice. In each round you read "
            "a sentence out loud and get a score for how clearly you said it.",
            role="body", wrap=True,
        ))

        chooser = Card()
        chooser.append(TypeLabel("Pick a challenger", role="title-2"))
        chooser.append(TypeLabel(
            "A challenger listens to your rounds. Picking one does not download "
            "it: the chooser has its own Download button when you are ready.",
            role="body", wrap=True,
        ))
        self.choose_button = Button(
            "Choose your challenger", variant="fill", icon="sparkles",
            on_click=self._choose,
        )
        chooser.append(self.choose_button)
        self.choice_line = TypeLabel("", role="lead", wrap=True)
        self.download_line = TypeLabel("", role="caption", wrap=True)
        chooser.append(self.choice_line)
        chooser.append(self.download_line)
        self.content.append(chooser)

        finish = Card()
        finish.append(TypeLabel("Ready to play", role="title-2"))
        finish.append(TypeLabel(
            "Start playing takes you Home, where your rounds and scores live.",
            role="body", wrap=True,
        ))
        self.start_button = Button(
            "Start playing", variant="key", icon="play", on_click=self._start,
        )
        finish.append(self.start_button)
        self.content.append(finish)

        self._refresh_state()

    # ---- Challenger chooser ----------------------------------------------

    def _choose(self, _button=None) -> None:
        """Open the shared dialog; choosing still never downloads by itself."""
        ChallengerDialog.ask(self, self.host, on_close=self._refresh_state)

    def _refresh_state(self) -> None:
        """Reload saved choices and report them honestly. Never navigates."""
        prefs = load_preferences()
        chosen = challenger_by_id(prefs.challenger)
        if chosen is not None:
            repo, files = chosen.repo, files_for(chosen)
            name, registered = chosen.name, size_label(chosen.size_mb)
        elif prefs.challenger == CUSTOM and prefs.byo_repo:
            repo, files = prefs.byo_repo, prefs.byo_files
            name, registered = f"custom · {repo}", ""
        else:
            self.choice_line.set_text("No challenger chosen yet.")
            self.download_line.set_text("")
            return

        self.choice_line.set_text(f"Current challenger: {name}")
        if files and is_installed(repo, files):
            size = self._mb_label(installed_size(repo, files))
            self.download_line.set_text(f"Ready on this device · {size} installed.")
        else:
            suffix = f" · {registered}" if registered else ""
            self.download_line.set_text(f"Not downloaded yet{suffix}.")

    @staticmethod
    def _mb_label(size: int) -> str:
        return f"{size / 1_000_000:.1f} MB"

    # ---- Completing setup ------------------------------------------------

    def _start(self, _button=None) -> None:
        """The only route that marks setup done and leaves onboarding."""
        prefs = load_preferences()
        prefs.onboarding_done = True
        save_preferences(prefs)
        self.on_start()
