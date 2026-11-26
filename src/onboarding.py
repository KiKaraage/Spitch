#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""First-run setup: one centred Welcome column and a modal challenger card.

Welcome holds the app logo, the heading, one body paragraph and the button that
opens the shared challenger modal. There are no step captions and no skip link:
the sensitivity of "Finish setup" on the Ready page is the only honest signal,
and it follows installed files. Dismissing the modal saves nothing and starts
no download; only the check-marked Finish button persists the done flag.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import Button, TypeLabel  # noqa: E402

from about import APP_ID, _icon_path  # noqa: E402
from challenger import CUSTOM, ChallengerFlow  # noqa: E402
from models import challenger_by_id, files_for, is_installed  # noqa: E402
from preferences import load_preferences, save_preferences  # noqa: E402
from ui import Page, hero_art  # noqa: E402


class OnboardingView(Page):
    """A plain page: a faint pattern behind one centred Welcome column."""

    def __init__(self, host, on_start) -> None:
        super().__init__()
        self.host = host
        self.on_start = on_start
        self.set_margin_top(0)
        self.set_margin_bottom(12)
        self.set_spacing(0)

        self.pages = Gtk.Stack(hexpand=True, vexpand=True)
        welcome = Gtk.Overlay(hexpand=True, vexpand=True)
        # The pattern is the overlay's child, so it paints behind the column.
        welcome.set_child(hero_art())
        column = Adw.Clamp(maximum_size=520, tightening_threshold=520,
                           halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        column.set_child(self._build_welcome())
        welcome.add_overlay(column)
        self.pages.add_named(welcome, "welcome")
        self.pages.add_named(self._build_ready(), "ready")
        self.append(self.pages)
        self.pages.set_visible_child_name("welcome")

        self.flow = ChallengerFlow(
            host,
            on_discard=self._show_welcome,
            on_installed=self._refresh_state,
            on_continue=self._show_ready,
        )
        self._refresh_state()

    @staticmethod
    def _centred(value: str, role: str) -> TypeLabel:
        """Centre a type label the way About's dialog does."""
        label = TypeLabel(value, role=role, wrap=True)
        label.set_halign(Gtk.Align.CENTER)
        label.label.set_xalign(0.5)
        label.label.set_justify(Gtk.Justification.CENTER)
        return label

    # ---- Headless demo -----------------------------------------------------

    def show_demo(self, state: str) -> None:
        """Reveal a named setup screen for a headless probe; save nothing."""
        if state == "choose":
            self._show_flow()
        elif state == "ready":
            self.pages.set_visible_child_name("ready")

    # ---- Welcome ------------------------------------------------------------

    @staticmethod
    def _logo() -> Gtk.Widget:
        path = _icon_path()
        if path is None:
            icon = Gtk.Image.new_from_icon_name(APP_ID)
        else:
            icon = Gtk.Image.new_from_file(str(path))
        icon.set_pixel_size(60)
        return icon

    def _build_welcome(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        logo = self._logo()
        logo.set_halign(Gtk.Align.CENTER)
        box.append(logo)
        box.append(self._centred("Welcome to Spitch", "title-2"))
        box.append(self._centred(
            "Spitch is a small game for clearer speech. A challenger is the "
            "model that listens to your rounds and writes down what it heard.",
            "body",
        ))
        choose = Button("Choose your challenger", variant="key", icon="sparkles",
                        on_click=self._show_flow)
        # The button follows the column's width, never the window's.
        choose.set_hexpand(True)
        box.append(choose)
        return box

    def _show_flow(self, _button=None) -> None:
        """Open the shared modal; the Welcome page stays where it is."""
        self.flow.present(self)

    def _show_welcome(self, _button=None) -> None:
        self.pages.set_visible_child_name("welcome")
        self._refresh_state()

    # ---- Ready --------------------------------------------------------------

    def _build_ready(self) -> Gtk.Widget:
        column = Adw.Clamp(maximum_size=520, tightening_threshold=520,
                           halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(self._centred("Setup complete", "title-2"))
        self.ready_copy = self._centred("", "body")
        box.append(self.ready_copy)
        self.start_button = Button("Finish setup", variant="key", icon="check",
                                   on_click=self._start)
        self.start_button.set_hexpand(True)
        box.append(self.start_button)
        column.set_child(box)
        return column

    def _show_ready(self, _button=None) -> None:
        self._refresh_state()
        if self.start_button.get_sensitive():
            self.pages.set_visible_child_name("ready")

    # ---- Honest state -------------------------------------------------------

    def _active(self) -> tuple[str, bool]:
        prefs = load_preferences()
        item = challenger_by_id(prefs.challenger)
        if item is not None:
            return item.name, is_installed(item.repo, files_for(item))
        if prefs.challenger == CUSTOM and prefs.byo_repo:
            return f"custom · {prefs.byo_repo}", bool(prefs.byo_files) and \
                is_installed(prefs.byo_repo, prefs.byo_files)
        return "", False

    def _refresh_state(self) -> None:
        """Finish stays insensitive until files are really on the device."""
        name, installed = self._active()
        self.start_button.set_sensitive(installed)
        if installed:
            self.ready_copy.set_text(
                f"Setup is complete. Your challenger is {name}. "
                "Finish setup to go to Home."
            )
        else:
            self.ready_copy.set_text("Install a challenger to finish setup.")

    # ---- Completing setup ---------------------------------------------------

    def _start(self, _button=None) -> None:
        """The only route that marks setup done and leaves onboarding."""
        prefs = load_preferences()
        prefs.onboarding_done = True
        save_preferences(prefs)
        self.on_start()
