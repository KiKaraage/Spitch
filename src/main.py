#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Spitch — a game for a clearer voice, on LumaUI / GTK 4.

Home is the landing page: a "Let's play today!" daily goal at the top, a
last-round / personal-best row, and a table of the last five games (Level,
Score, Date & Time). Start pushes the play page through a NavigationTrail so Back
returns here. Wide windows put the play page's prompt and result panes side by
side; a phone keeps them stacked.

A new player sees the onboarding page first; finishing it persists a done flag
and opens Home. The app menu offers to replay setup, and Home's bottom row
manages challengers and shows past sessions. The app menu also opens a small
About card with the version and the real build stamp. The pages live in their
own modules: home.py, play.py, onboarding.py, with shared tokens and helpers
in ui.py. This file is just the window shell.

For headless checks, ``SPITCH_DEMO=<screen>`` opens one named screen at launch
with scratch data and clearly labelled demo states; see demo.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_ID = "io.github.kikaraage.Spitch"

# ``--version`` must work without gi / luma_appkit, so handle it first.
GAME_DIR = Path(__file__).resolve().parent.parent / "game"
sys.path.insert(0, str(GAME_DIR))

if any(flag in sys.argv for flag in ("--version", "-V", "-v", "--help", "-h")):
    try:
        from build_info import VERSION, build_commit, build_timestamp, local_build_date
        print(f"Spitch {VERSION} ({build_commit()}) · {local_build_date()} · {build_timestamp()}")
    except Exception:
        print("Spitch 0.1.0")
    raise SystemExit(0)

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

from about import show_about  # noqa: E402
from demo import isolate_data, requested, route as demo_route  # noqa: E402
from home import HomeView  # noqa: E402
from onboarding import OnboardingView  # noqa: E402
from play import PlayView  # noqa: E402
from preferences import load_preferences  # noqa: E402
from start_gate import StartGate  # noqa: E402
from records import AttemptsView  # noqa: E402
from build_info import VERSION, build_commit, build_timestamp, local_build_date  # noqa: E402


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

        self.island = Island()
        self.island.set_name("spitch-main")
        self.host = ToastHost(self.island)

        self.trail = NavigationTrail(Place("home", "Home"), on_change=self._show_place)

        self.home = HomeView(self._start, self.host, self._open_records)
        self.onboarding = OnboardingView(self.host, self._finish_onboarding)
        self.records = AttemptsView(self.trail, self._start)
        self.play = PlayView(self.trail, self.host, on_scored=self.home.refresh)
        self.gate = StartGate(self._start_with_choice)
        self.stack = Gtk.Stack()
        self.stack.add_named(self.home, "home")
        self.stack.add_named(self.onboarding, "onboarding")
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

        # Home's bottom row: "Show sessions" + "Manage your challengers" are
        # long enough to clip on a narrow phone. Keep them side by side when
        # there is room (wide), stack them and hide the middle spacer when
        # narrow.
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 420sp"))
        narrow.add_setter(self.home.bottom, "orientation", Gtk.Orientation.VERTICAL)
        narrow.add_setter(self.home._bottom_spacer, "visible", False)
        self.add_breakpoint(narrow)

        self.set_body(self.host)
        # A saved file with no flag reads as False, so an existing player gets
        # one setup pass before Home. A returning player goes straight Home.
        first_run = not load_preferences().onboarding_done
        self.stack.set_visible_child(self.onboarding if first_run else self.home)
        bind_navigation_input(self, self.trail.back, self.trail.forward)

    def _show_place(self, place: Place, _direction: str) -> None:
        """Render a step of the trail: Home or the play page."""
        if place.view != "play":
            self.play.suspend()
        page = self.play if place.view == "play" else self.views[place.view]
        self.stack.set_visible_child(page)

    @property
    def views(self) -> dict[str, Gtk.Widget]:
        return {"home": self.home, "records": self.records}

    def _start(self, _button=None) -> None:
        self.gate.present(self)

    def _start_with_choice(self, choice) -> None:
        self.play.start_round(choice)
        self.trail.start(Place("home", "Home"))
        self.trail.open(Place("play", "Play"))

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


def _print_version() -> None:
    try:
        print(f"Spitch {VERSION} ({build_commit()}) · {local_build_date()} · {build_timestamp()}")
    except Exception:
        print("Spitch 0.1.0")


def main() -> int:
    if any(flag in sys.argv for flag in ("--version", "-V", "-v", "--help", "-h")):
        _print_version()
        return 0
    return SpitchApplication().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
