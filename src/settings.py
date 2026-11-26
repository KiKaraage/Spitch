#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Settings: open the shared challenger modal, and pick languages.

`src/challenger.py` owns one modal card shared with onboarding: the choice
list, the download states and the custom-model page. Settings opens it from a
labelled button and reloads preferences on close, so its "Current challenger"
line stays honest. Languages stay here as several Checkbox rows inside a Luma
`Inset(padding="list")`, because LumaUI 0.1 has no multiselect part.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Checkbox,
    Inset,
    PageHeader,
    Toast,
    TypeLabel,
)

from challenger import CUSTOM, ChallengerFlow  # noqa: E402
from models import challenger_by_id  # noqa: E402
from preferences import load_preferences, save_preferences  # noqa: E402
from sentences import available_languages, language_name  # noqa: E402
from ui import CONTENT_MAX_WIDTH, PAGE_MARGIN, Page, centre_back_glyph  # noqa: E402

CUSTOM = "custom"


class SettingsView(Page):
    """A trail page pushed from Home, with no action bar of its own."""

    def __init__(self, trail, host, on_replay) -> None:
        super().__init__()
        self.trail = trail
        self.host = host
        self.on_replay = on_replay
        self.prefs = load_preferences()
        self.header = PageHeader(trail)
        centre_back_glyph(self.header)
        self.append(self.header)

        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.content, f"set_margin_{side}")(PAGE_MARGIN)
        # LumaUI's 720 measure stops long settings from stretching across a
        # tablet or desktop. Threshold == maximum: below 720 a phone keeps the
        # full width, with none of Adw.Clamp's extra tightening margin.
        self.clamp = Adw.Clamp(maximum_size=CONTENT_MAX_WIDTH,
                               tightening_threshold=CONTENT_MAX_WIDTH)
        self.clamp.set_child(self.content)
        scroll = Gtk.ScrolledWindow(vexpand=True,
                                    hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.clamp)
        self.append(scroll)

        self.flow = ChallengerFlow(
            host,
            on_discard=self._refresh_chooser,
            on_installed=self._refresh_chooser,
            on_continue=self._close_flow,
        )

        self._build_chooser()
        self._build_languages()
        self._build_replay()

    # ---- Headless demo ----------------------------------------------------

    def show_demo(self, state: str) -> None:
        """Open the shared modal for a headless probe; save nothing."""
        if state == "challenger":
            self._show_flow()

    # ---- Challenger chooser ----------------------------------------------

    def _build_chooser(self) -> None:
        self.content.append(TypeLabel("Challenger", role="title-1"))
        self.content.append(TypeLabel(
            "The challenger listens to your rounds. Change it or bring your own model.",
            role="body", wrap=True,
        ))
        self.chooser_button = Button(
            "Choose your challenger", variant="fill", icon="sparkles",
            on_click=self._show_flow,
        )
        self.content.append(self.chooser_button)
        self.chooser_state = TypeLabel("", role="caption", wrap=True)
        self.content.append(self.chooser_state)
        self._refresh_chooser()

    def _refresh_chooser(self, _button=None) -> None:
        """Reload the saved choice: the modal may have installed one."""
        self.prefs = load_preferences()
        chosen = challenger_by_id(self.prefs.challenger)
        if chosen is not None:
            self.chooser_state.set_text(f"Current challenger: {chosen.name}")
        elif self.prefs.challenger == CUSTOM and self.prefs.byo_repo:
            self.chooser_state.set_text(f"Current challenger: custom · {self.prefs.byo_repo}")
        else:
            self.chooser_state.set_text("No challenger chosen yet.")

    def _show_flow(self, _button=None) -> None:
        """Open the shared modal; the Settings page stays underneath it."""
        self._refresh_chooser()
        self.flow.present(self.chooser_button)

    def _close_flow(self, _button=None) -> None:
        """Continue after a successful install: dismiss and refresh the label."""
        self.flow.close()
        self._refresh_chooser()

    # ---- Languages -------------------------------------------------------

    def _build_languages(self) -> None:
        self.content.append(TypeLabel("Languages", role="title-1"))
        self.content.append(TypeLabel(
            "Rounds draw sentences from every language you select.", role="body", wrap=True,
        ))
        self.lang_box = Inset(padding="list")
        self.lang_checks: dict[str, Checkbox] = {}
        for code in available_languages():
            row, mark = self._check_row(
                language_name(code), code in self.prefs.languages,
                lambda checked, chosen=code: self._toggle_language(chosen, checked),
            )
            self.lang_checks[code] = mark
            self.lang_box.append(row)
        self.content.append(self.lang_box)

    @staticmethod
    def _check_row(label: str, checked: bool, on_toggle, note: str | None = None):
        """A Luma checkbox mark in a tappable row, for several-at-once choices."""
        mark = Checkbox(checked=checked)
        button = Gtk.Button(accessible_role=Gtk.AccessibleRole.CHECKBOX)
        button.add_css_class("lumaui-panel-row")
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        line.append(mark)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        words.append(TypeLabel(label, role="body", wrap=True))
        if note:
            words.append(TypeLabel(note, role="caption"))
        line.append(words)
        button.set_child(line)
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.update_state([Gtk.AccessibleState.CHECKED], [int(checked)])

        def activate(_button) -> None:
            mark.set_checked(not mark.checked)
            button.update_state([Gtk.AccessibleState.CHECKED], [int(mark.checked)])
            on_toggle(mark.checked)

        button.connect("clicked", activate)
        return button, mark

    def _toggle_language(self, code: str, enabled: bool) -> None:
        if enabled:
            if code not in self.prefs.languages:
                self.prefs.languages += (code,)
        else:
            if len(self.prefs.languages) == 1:
                self.lang_checks[code].set_checked(True)
                Toast.show(self.host, "Keep at least one language", kind="warning")
                return
            self.prefs.languages = tuple(item for item in self.prefs.languages if item != code)
        save_preferences(self.prefs)
        Toast.show(self.host, "Languages saved", kind="saved")

    # ---- Replay setup ----------------------------------------------------

    def _build_replay(self) -> None:
        self.content.append(TypeLabel("Setup", role="title-1"))
        self.content.append(TypeLabel(
            "Replay the first-run steps to look them over again. Your choices "
            "stay as they are and no new player is created.",
            role="body", wrap=True,
        ))
        self.replay_button = Button(
            "Replay setup", variant="plain", icon="rotate-ccw",
            on_click=self._replay,
        )
        self.content.append(self.replay_button)

    def _replay(self, _button=None) -> None:
        """Ask main.py to show setup again; this is a replay, not a first run."""
        self.on_replay()
