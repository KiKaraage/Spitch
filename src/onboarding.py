#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Two-step first-run setup: choose a challenger, then Ready to play.

The hero fills the top of the window; the steps live in the lower half. Step 1
is the inline `ChallengerFlow`, so choosing, downloading, success and error are
states of one step rather than a modal on top of the page. Step 2 is only
reachable once a challenger's files are really on the device.

Finishing setup and leaving for Home live in `_start` alone: a discard from the
chooser never marks setup done or changes the active challenger.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk  # noqa: E402


from luma_appkit import Button, TypeLabel, icons  # noqa: E402

from challenger import CUSTOM, ChallengerFlow  # noqa: E402
from models import challenger_by_id, files_for, is_installed  # noqa: E402
from preferences import load_preferences, save_preferences  # noqa: E402
from ui import PAGE_MARGIN, Page, hero_art  # noqa: E402


class OnboardingView(Page):
    """A plain page in the island: decorative hero above, two steps below."""

    def __init__(self, host, on_start) -> None:
        super().__init__()
        self.host = host
        self.on_start = on_start
        self.set_margin_top(0)
        self.set_margin_bottom(12)
        self.set_spacing(0)

        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        hero.set_margin_top(8)
        hero.set_margin_start(PAGE_MARGIN)
        hero.set_margin_end(PAGE_MARGIN)
        hero.append(hero_art())
        # A click on the hero is a click outside the chooser: discard, like ✕.
        click = Gtk.GestureClick()
        click.connect("pressed", self._hero_pressed)
        hero.add_controller(click)
        self.append(hero)

        lower = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        lower.set_valign(Gtk.Align.END)
        lower.set_vexpand(True)
        lower.set_hexpand(True)
        lower.set_margin_start(PAGE_MARGIN)
        lower.set_margin_end(PAGE_MARGIN)
        lower.set_margin_bottom(PAGE_MARGIN)
        self.append(lower)

        indicator = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self.step1_mark = icons.image("circle", pixel_size=14)
        self.step2_mark = icons.image("lock", pixel_size=14)
        indicator.append(self._step("1 Choose challenger", self.step1_mark))
        indicator.append(self._step("2 Ready to play", self.step2_mark))
        lower.append(indicator)

        self.states = Gtk.Stack()
        self.states.add_named(self._build_intro(), "intro")
        self.flow = ChallengerFlow(
            host,
            on_discard=self._show_intro,
            on_installed=self._refresh_state,
            on_continue=self._show_ready,
        )
        self.states.add_named(self.flow, "choose")
        self.states.add_named(self._build_ready(), "ready")
        lower.append(self.states)
        self._refresh_state()

        # Keep the flow's natural height inside the window: at 294px high the
        # list scrolls in the space below the hero, rather than pushing the
        # header and footer out of the island. The single scroller is in the
        # flow itself, so there is never a second scroll viewport.
        self._flow_cap = -1
        self.add_tick_callback(self._fit_flow)

    def _fit_flow(self, _widget, _clock) -> bool:
        root = self.get_root()
        height = root.get_height() if root is not None else 0
        if height > 0:
            cap = max(40, min(260, height - 250))
            if cap != self._flow_cap:
                self._flow_cap = cap
                self.flow.scroller.set_max_content_height(cap)
                self.flow.scroller.set_size_request(-1, cap)
                self.queue_resize()
        return True

    @staticmethod
    def _step(text: str, mark: Gtk.Widget) -> Gtk.Widget:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.append(mark)
        row.append(TypeLabel(text, role="label"))
        return row

    # ---- Step 1 ------------------------------------------------------------

    def _build_intro(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(TypeLabel("Welcome to Spitch", role="title-2"))
        box.append(TypeLabel(
            "Spitch is a small game for clearer speech. A challenger is the "
            "model that listens to your rounds and writes down what it heard.",
            role="body", wrap=True,
        ))
        box.append(Button("Choose your challenger", variant="key", icon="sparkles",
                          on_click=self._show_flow))
        self.skip_button = Button("Go to Ready to play", variant="plain",
                                  on_click=self._show_ready)
        box.append(self.skip_button)
        return box

    def _show_flow(self, _button=None) -> None:
        self.flow.open()
        self.states.set_visible_child_name("choose")

    def _show_intro(self, _button=None) -> None:
        self.states.set_visible_child_name("intro")
        self._refresh_state()

    def _hero_pressed(self, _gesture, _count, _x, _y) -> None:
        if self.states.get_visible_child_name() == "choose":
            self.flow.click_outside()

    # ---- Step 2 ------------------------------------------------------------

    def _build_ready(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.append(TypeLabel("Ready to play", role="title-2"))
        self.ready_copy = TypeLabel("", role="body", wrap=True)
        box.append(self.ready_copy)
        self.start_button = Button("Start playing", variant="key", icon="play",
                                   on_click=self._start)
        box.append(self.start_button)
        return box

    def _show_ready(self, _button=None) -> None:
        self._refresh_state()
        if self.start_button.get_sensitive():
            self.states.set_visible_child_name("ready")

    # ---- Honest state ------------------------------------------------------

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
        """The indicator follows installed files, never a page visit."""
        name, installed = self._active()
        self.step1_mark.set_from_icon_name(icons.icon_name("check" if installed else "circle"))
        self.step2_mark.set_from_icon_name(icons.icon_name("check" if installed else "lock"))
        self.skip_button.set_visible(installed)
        self.start_button.set_sensitive(installed)
        if installed:
            self.ready_copy.set_text(
                f"Read five sentences out loud. Your active challenger is "
                f"{name}, and each round ends with a clarity score."
            )
        else:
            self.ready_copy.set_text("Install a challenger to unlock this step.")

    # ---- Completing setup --------------------------------------------------

    def _start(self, _button=None) -> None:
        """The only route that marks setup done and leaves onboarding."""
        prefs = load_preferences()
        prefs.onboarding_done = True
        save_preferences(prefs)
        self.on_start()
