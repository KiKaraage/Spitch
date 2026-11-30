#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The start gate: choose a challenge before every round.

The card is a Luma `Card` presented through `LayerHost.present_modal`, like the
challenger chooser. A text-only `ModeSwitch` acts as the three tabs; each
language and challenger is a wrapped side switcher with a directional slide.
Nothing is written until Start: Cancel, Escape and the scrim keep the previous
choice for next time.
"""

from __future__ import annotations

from dataclasses import replace

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Pango, Gtk  # noqa: E402

from luma_appkit.lumaui_tokens import MESSAGE_BUBBLE  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    IconOnlyButton,
    Inset,
    LayerHost,
    ModeSwitch,
    TypeLabel,
    reduced_motion,
)

from challenger import CUSTOM  # noqa: E402
from models import (
    CURATED,
    challenger_by_id,
    files_for,
    is_installed,
)  # noqa: E402
from modes import (  # noqa: E402
    MODE_META,
    MODES,
    ModeChoice,
    clamp_choice,
    challengers_for,
    languages_for,
    step,
    supports,
)
from preferences import load_preferences, save_preferences  # noqa: E402
from sentences import available_languages, language_name, translation_languages  # noqa: E402

SLIDE_MS = 180


class SideSwitcher(Gtk.Box):
    """[<] [ value ] [>] with a short slide in the direction of travel."""

    def __init__(self, caption: str, field: str, on_step) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                         accessible_role=Gtk.AccessibleRole.GROUP)
        self.field = field
        self.label = TypeLabel(caption, role="label")
        self.append(self.label)
        # A Luma Inset is a recessed well: children sit in it with no borders
        # or hairlines of their own (see lumaui-inset-well-css). The chevrons
        # use the raised icon-button surface, the secondary button treatment.
        self.well = Inset(padding="none", spacing=4,
                          orientation=Gtk.Orientation.HORIZONTAL)
        row = self.well
        # Lucide buttons take on_click() with no argument (see content_controls).
        # Previous/Next hug the card edges; the fixed value box stays centred.
        self.previous = IconOnlyButton("chevron-left", f"Previous {caption}",
                                       size="row", raised=True, on_click=lambda: on_step(field, -1))
        self.previous.set_halign(Gtk.Align.START)
        self.next = IconOnlyButton("chevron-right", f"Next {caption}",
                                   size="row", raised=True, on_click=lambda: on_step(field, 1))
        self.next.set_halign(Gtk.Align.END)
        self.stack = Gtk.Stack()
        # Fixed value width from LumaUI's message measure, so switching a
        # language never resizes the row or shifts the edge buttons.
        VALUE_WIDTH = MESSAGE_BUBBLE["max_width"] - 232  # 288: fixed value box
        self.stack.set_size_request(VALUE_WIDTH, -1)
        self.stack.set_hexpand(False)
        self.stack.set_halign(Gtk.Align.CENTER)
        self.stack.set_hhomogeneous(True)
        self.stack.set_vhomogeneous(True)
        value_box = Gtk.Box(halign=Gtk.Align.CENTER, hexpand=False)
        self.labels = {
            "first": TypeLabel("", role="title-2", wrap=True),
            "second": TypeLabel("", role="title-2", wrap=True),
        }
        for name, widget in self.labels.items():
            widget.set_halign(Gtk.Align.CENTER)
            widget.label.set_xalign(0.5)
            # set_size_request is a MINIMUM: a long native name still asks for
            # its full width. Clamp the inner label's natural request too.
            widget.label.set_max_width_chars(24)
            widget.label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            self.stack.add_named(widget, name)
        self.stack.set_parent(value_box)
        self.visible_name = "first"
        for part in (self.previous, value_box, self.next):
            row.append(part)
        self.append(row)

    def set_bounds(self, count: int) -> None:
        """Only one choice means neither arrow can move; disable both."""
        enabled = count > 1
        self.previous.set_sensitive(enabled)
        self.next.set_sensitive(enabled)

    def show(self, text: str, direction: int = 0) -> None:
        """Slide the new value in from the side the player pressed."""
        other = "second" if self.visible_name == "first" else "first"
        if self.labels[other].get_text() == text and not direction:
            return
        self.labels[other].set_text(text)
        if reduced_motion():
            self.stack.set_transition_type(Gtk.StackTransitionType.NONE)
        else:
            self.stack.set_transition_type(
                Gtk.StackTransitionType.SLIDE_LEFT if direction >= 0
                else Gtk.StackTransitionType.SLIDE_RIGHT)
        self.stack.set_transition_duration(SLIDE_MS)
        self.stack.set_visible_child_name(other)
        self.visible_name = other

    def current(self) -> str:
        return self.labels[self.visible_name].get_text()


class StartGate(Gtk.Box):
    """One modal session: pick a mode, A, B and challenger, then Start."""

    WIDTH = MESSAGE_BUBBLE["max_width"] - 120  # 400: inside a phone's width

    def __init__(self, on_start) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.on_start = on_start
        self.prefs = load_preferences()
        self.available = available_languages()
        self.translated = translation_languages()
        self.choice = self._from_prefs()
        self.handle = None
        self._where = None
        self._flow = None

        self.card = Card(self, padded=True)
        self.card.add_css_class("lumaui-dialog")
        self.card.set_size_request(self.WIDTH, -1)

        self.append(TypeLabel("Choose your challenge", role="title-1"))
        self.modes = ModeSwitch(
            [(key, MODE_META[key]["label"]) for key in MODES],
            current=self.choice.mode, fill=True, on_change=self._mode_changed,
            label="Challenge mode",
        )
        self.modes.set_hexpand(True)
        self.append(self.modes)
        self.description = TypeLabel("", role="body", wrap=True)
        self.description.set_halign(Gtk.Align.CENTER)
        self.description.label.set_xalign(0.5)
        self.append(self.description)

        self.switchers = {
            field: SideSwitcher(caption, field, self._step)
            for field, caption in (
                ("language_a", "Language A"),
                ("language_b", "Language B"),
                ("challenger", "Challenger"),
            )
        }
        for field in ("language_a", "language_b", "challenger"):
            self.append(self.switchers[field])

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12,
                          halign=Gtk.Align.END)
        actions.append(Button("Cancel", variant="plain", on_click=self._cancel))
        self.primary = Button("Start", variant="key", icon="play",
                              on_click=self._start)
        actions.append(self.primary)
        self.append(actions)
        self._sync()

    # ---- pure choice helpers --------------------------------------------

    def _from_prefs(self) -> ModeChoice:
        return clamp_choice(
            ModeChoice(mode=self.prefs.mode, language_a=self.prefs.language_a,
                       language_b=self.prefs.language_b, challenger=self.prefs.challenger,
                       byo_language=self.prefs.byo_language),
            self.available, translated=self.translated, installed=self._installed(),
        )

    def _installed(self) -> tuple[str, ...]:
        ids = [item.id for item in CURATED
               if is_installed(item.repo, files_for(item))]
        if self.prefs.byo_repo and self.prefs.byo_files and \
                is_installed(self.prefs.byo_repo, self.prefs.byo_files):
            ids.append(CUSTOM)
        return tuple(ids)

    def _include_byo(self) -> bool:
        return bool(self.prefs.byo_repo and self.prefs.byo_files)

    def _allowed(self, field: str) -> tuple[str, ...]:
        if field == "mode":
            return MODES
        if field == "language_a":
            return languages_for(self.choice, self.available, translated=self.translated)
        if field == "language_b":
            installed = self._installed()
            return tuple(code for code in self.translated
                         if code != self.choice.language_a
                         and any(supports(cid, code, self.prefs.byo_language)
                                 for cid in installed))
        return challengers_for(self.choice, installed=self._installed(),
                               include_byo=self._include_byo(),
                               byo_language=self.prefs.byo_language)

    def _repo(self, challenger_id: str) -> str:
        item = challenger_by_id(challenger_id)
        if item is not None:
            return item.repo
        return self.prefs.byo_repo

    def _challenger_files(self, challenger_id: str) -> tuple[str, ...]:
        item = challenger_by_id(challenger_id)
        if item is not None:
            return files_for(item)
        from models import sherpa_files
        try:
            return sherpa_files(self.prefs.byo_files)
        except ValueError:
            return ()

    @staticmethod
    def _display(field: str, value: str, prefs) -> str:
        if field == "mode":
            return MODE_META[value]["label"]
        if field in ("language_a", "language_b"):
            try:
                return language_name(value)
            except ValueError:
                return value
        item = challenger_by_id(value)
        if item is not None:
            return item.name
        return prefs.byo_repo or "Your challenger" if value == CUSTOM else value

    # ---- interaction ------------------------------------------------------

    def _mode_changed(self, key: str) -> None:
        self.choice = clamp_choice(replace(self.choice, mode=key), self.available,
                                   translated=self.translated, installed=self._installed())
        if self.modes.current != key:
            self.modes.set_current(key)
        self._sync()

    def _step(self, field: str, direction: int) -> None:
        self.choice = step(self.choice, field, direction, self.available,
                           translated=self.translated, installed=self._installed(),
                           include_byo=self._include_byo(),
                           byo_language=self.prefs.byo_language)
        self.switchers[field].show(
            self._display(field, getattr(self.choice, field), self.prefs), direction)
        self._sync(skip=field)

    def _sync(self, skip: str | None = None) -> None:
        self.description.set_text(MODE_META[self.choice.mode]["description"])
        self.switchers["language_b"].set_visible(self.choice.mode == "translate")
        for field, switcher in self.switchers.items():
            switcher.set_bounds(len(self._allowed(field))) if field != "mode" else None
        needed = self._challenger_files(self.choice.challenger)
        installed = needed and is_installed(self._repo(self.choice.challenger), needed)
        self.primary.set_label_text("Start" if installed else "Download")
        self.primary.set_chosen(not installed)
        for field, switcher in self.switchers.items():
            if field == skip:
                continue
            value = getattr(self.choice, field)
            text = self._display(field, value, self.prefs)
            if switcher.current() != text:
                # A re-filter after another field changed: no slide, just truth.
                switcher.show(text)

    # ---- presenting -------------------------------------------------------

    def present(self, where: Gtk.Widget, *, demo_mode: str | None = None) -> None:
        """Open over `where` with the remembered choice preselected."""
        self._where = where
        self.prefs = load_preferences()
        self.choice = self._from_prefs()
        if demo_mode in MODES:
            self.choice = clamp_choice(replace(self.choice, mode=demo_mode),
                                       self.available, translated=self.translated,
                                       installed=self._installed())
        if self.modes.current != self.choice.mode:
            self.modes.set_current(self.choice.mode)
        self._sync()
        host = LayerHost.window_host(where)
        self.handle = host.present_modal(self.card, on_cancel=self._on_cancel)

    def _close(self) -> None:
        handle, self.handle = self.handle, None
        if handle is not None:
            handle.close()

    def _on_cancel(self) -> None:
        """Escape, scrim and Cancel all save nothing."""
        self.handle = None

    def _cancel(self, _button=None) -> None:
        handle, self.handle = self.handle, None
        if handle is not None:
            handle.cancel()

    def _start(self, _button=None) -> None:
        """Start now if installed, else open the challenger download flow."""
        needed = self._challenger_files(self.choice.challenger)
        if not needed or not is_installed(self._repo(self.choice.challenger), needed):
            from challenger import ChallengerFlow
            self._close()
            # Keep the flow alive for the card's lifetime. Both a completed
            # install and a discard return here, so the player is never left
            # on Home after downloading a challenger from the gate.
            self._flow = ChallengerFlow(
                self._where,
                on_discard=self._return_from_download,
                on_installed=lambda: None,
                on_continue=self._return_from_download,
            )
            self._flow.present(self._where)
            return
        self._commit()

    def _return_from_download(self) -> None:
        """Reopen the gate after the download card closes; defer one tick."""
        GLib.idle_add(self._reopen_after_download)

    def _reopen_after_download(self) -> bool:
        self._flow = None
        if self._where is not None:
            self.present(self._where)
        return False

    def _commit(self) -> None:
        """Persist a chosen challenger and hand the choice to the game."""
        prefs = load_preferences()
        prefs.mode = self.choice.mode
        prefs.language_a = self.choice.language_a
        prefs.language_b = self.choice.language_b
        prefs.challenger = self.choice.challenger
        prefs.byo_language = self.prefs.byo_language
        save_preferences(prefs)
        self._close()
        self.on_start(self.choice)

