#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Spitch — a game for a clearer voice, on LumaUI / GTK 4.

Home is the landing page: a "Let's play today!" daily goal at the top, a
last-round / personal-best row, and a table of the last five games (Level,
Score, Date & Time). Start pushes the play page through a NavigationTrail so Back
returns here. Settings is a button on Home; there is no action bar or view
switcher. Wide windows put the play page's prompt and result panes side by
side; a phone keeps them stacked.

A new player sees the onboarding page first; finishing it persists a done flag
and opens Home. Settings offers an explicit replay of those steps. The app menu
opens a small About card with the version and the real build stamp. The pages
live in their own modules: home.py, play.py, settings.py and onboarding.py,
with shared tokens and helpers in ui.py. This file is just the window shell.

For headless checks, ``SPITCH_DEMO=<screen>`` opens one named screen at launch
with scratch data and clearly labelled demo states; see demo.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    AppWindow,
    Command,
    CommandGroup,
    CommandRegistry,
    Island,
    NavigationTrail,
    Place,
    ToastHost,
    bind_navigation_input,
    install_lumaui,
)

APP_ID = "io.github.kikaraage.Spitch"

# Capture, transcription and scoring live in the game folder. That folder uses
# top-level imports, so it goes on the path before the pages are imported; its
# heavy imports stay lazy.
GAME_DIR = Path(__file__).resolve().parent.parent / "game"
sys.path.insert(0, str(GAME_DIR))

from about import show_about  # noqa: E402
from demo import isolate_data, requested, route as demo_route  # noqa: E402
from home import HomeView  # noqa: E402
from onboarding import OnboardingView  # noqa: E402
from play import PlayView  # noqa: E402
from preferences import load_preferences  # noqa: E402
from start_gate import StartGate  # noqa: E402
from records import AttemptsView  # noqa: E402
from settings import SettingsView  # noqa: E402


class SpitchWindow(AppWindow):
    def __init__(self, application: Adw.Application) -> None:
        # A demo must redirect saved data before any view loads preferences or
        # scores. The subtitle says plainly which screen is being shown.
        isolate_data()
        demo_screen = requested()
        commands = CommandRegistry((
            CommandGroup(None, (
                Command("spitch.start", "Start game", self._start, icon="play",
                        shortcut=("Ctrl", "N")),
            )),
            CommandGroup(None, (
                Command("spitch.replay", "Replay setup", self._replay_onboarding,
                        icon="rotate-ccw"),
                Command("app.about", "About Spitch", self._about, icon="info"),
                Command("application.quit", "Quit Spitch", application.quit,
                        icon="log-out", shortcut=("Ctrl", "Q")),
            )),
        ))
        super().__init__(
            application=application,
            app_id=APP_ID,
            title="Spitch",
            icon_name=APP_ID,
            commands=commands,
            subtitle=f"demo · {demo_screen}" if demo_screen else "a game for a clearer voice",
            size_class="regular",
            minimum_width=360,
            minimum_height=294,
        )

        # The island holds the pages; the play page and Settings are pushed
        # behind Home through the trail. ToastHost lets errors report without
        # an action bar. Onboarding sits on the stack but is never a trail
        # step, so Back can never return to setup.
        self.island = Island()
        self.island.set_name("spitch-main")
        self.host = ToastHost(self.island)

        # Back is a place in a NavigationTrail, not a lone icon button. Create
        # it before Settings, whose PageHeader shares it.
        self.trail = NavigationTrail(Place("home", "Home"), on_change=self._show_place)

        self.home = HomeView(self._start, self._open_settings, self._open_records)
        self.onboarding = OnboardingView(self.host, self._finish_onboarding)
        self.settings = SettingsView(self.trail, self.host)
        self.records = AttemptsView(self.trail, self._start)
        self.play = PlayView(self.trail, self.host, on_scored=self.home.refresh)
        self.gate = StartGate(self._start_with_choice)
        self.stack = Gtk.Stack()
        self.stack.add_named(self.home, "home")
        self.stack.add_named(self.onboarding, "onboarding")
        self.stack.add_named(self.settings, "settings")
        self.stack.add_named(self.records, "records")
        self.stack.add_named(self.play, "play")
        self.island.append(self.stack)

        # Wide (and fold) windows put the two panes side by side; a phone keeps
        # them stacked. Homogeneous is set on the box itself so both shapes
        # split 50:50. Both tablet orientations are above 600sp, so both split
        # and fill the view; the gap sits on the fold crease, not under a pane.
        # Home's own clamps carry a fixed 720 maximum, so they do not depend on
        # this breakpoint being applied.
        wide = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("min-width: 600sp"))
        wide.add_setter(self.play.panes, "orientation", Gtk.Orientation.HORIZONTAL)
        self.add_breakpoint(wide)

        self.set_body(self.host)
        # A saved file with no flag reads as False, so an existing player gets
        # one setup pass before Home. A returning player goes straight Home.
        first_run = not load_preferences().onboarding_done
        self.stack.set_visible_child(self.onboarding if first_run else self.home)
        bind_navigation_input(self, self.trail.back, self.trail.forward)

    def _show_place(self, place: Place, _direction: str) -> None:
        """Render a step of the trail: Home, Settings or the play page."""
        if place.view != "play":
            # Leaving mid-round stops the countdown and any pending return;
            # the round itself stays on the view until Start begins a new one.
            self.play.suspend()
        page = self.play if place.view == "play" else self.views[place.view]
        self.stack.set_visible_child(page)

    @property
    def views(self) -> dict[str, Gtk.Widget]:
        """The trail pages that are not the play page."""
        return {"home": self.home, "settings": self.settings, "records": self.records}

    def _start(self, _button=None) -> None:
        # Every Start opens the card; it carries the remembered choice.
        self.gate.present(self)

    def _start_with_choice(self, choice) -> None:
        # Keep Home as the root, so Back lands on the refreshed scoreboard.
        self.play.start_round(choice)
        self.trail.start(Place("home", "Home"))
        self.trail.open(Place("play", "Play"))

    def _open_settings(self) -> None:
        self.trail.start(Place("home", "Home"))
        self.trail.open(Place("settings", "Settings"))

    def _open_records(self) -> None:
        self.records.refresh()
        self.trail.start(Place("home", "Home"))
        self.trail.open(Place("records", "Records"))

    def show_home(self) -> None:
        """Land on Home with Home as the trail root."""
        self.trail.start(Place("home", "Home"))
        self.stack.set_visible_child(self.home)

    def _finish_onboarding(self) -> None:
        """Leave setup for Home. Onboarding already saved the done flag."""
        self.show_home()

    def _about(self) -> None:
        """Open the About card from the app menu. It closes itself."""
        self._about_handle = show_about(self)

    def _replay_onboarding(self) -> None:
        """Reopen setup on request; it is never a trail step or a new first run."""
        self.trail.start(Place("home", "Home"))
        self.stack.set_visible_child(self.onboarding)

    def _to_switcher(self) -> None:
        self.trail.back()


class SpitchApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID)

    def do_activate(self) -> None:
        # install_lumaui() loads the stylesheets *and* registers the Lucide glyphs
        # with the icon theme. install_appkit() alone leaves icons blank off a Luma.
        install_lumaui()
        window = self.get_active_window() or SpitchWindow(self)
        window.present()
        # After present() the window has a root, so the About modal can
        # install its host; other screens only need the built window.
        demo_route(window)


def main() -> int:
    return SpitchApplication().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
