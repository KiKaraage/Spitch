#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Play: the prompt and speech panes, and the Speak button's UI states.

Audio capture and model inference live in speech.py and inference.py; this
module only draws the page and reacts to their callbacks.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import Button, Card, PageHeader, Toast, TypeLabel  # noqa: E402
from luma_appkit.lumaui_tokens import INSET, MESSAGE_BUBBLE  # noqa: E402

from inference import DEFAULT_MODEL
from speech import capture_round
from storage import add_score
from ui import PAGE_INSET, PANE_GUTTER, centre_back_glyph, svg_image, title


class PlayView(Gtk.Box):
    """The play page: a reading pane, a speech pane, and the Speak flow."""

    def __init__(self, trail, host, on_scored=None) -> None:
        # The scroll viewport clips a card's outside ring/shadow, so the inset
        # belongs inside the scroller. The page itself only insets the header's
        # top and sides; the panes carry the rest, keeping every card clear of
        # the viewport.
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.trail = trail
        self.host = host
        self._on_scored = on_scored
        self._listening = False
        self.set_margin_top(PAGE_INSET)
        self.header = PageHeader(self.trail, meta=("5 sentences",))
        self.header.set_margin_start(PAGE_INSET)
        self.header.set_margin_end(PAGE_INSET)
        centre_back_glyph(self.header)
        self.append(self.header)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        # A plain Box takes a natural size per child (~60:40 wide, uneven when
        # stacked). Homogeneous gives exact halves on both axes: side by side
        # at tablet widths, top and bottom on a phone, with the centred gutter
        # on the fold crease.
        self.panes = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=PANE_GUTTER,
            homogeneous=True,
        )
        self.panes.set_margin_top(PAGE_INSET)
        self.panes.set_margin_bottom(PAGE_INSET)
        self.panes.set_margin_start(PAGE_INSET)
        self.panes.set_margin_end(PAGE_INSET)
        scroll.set_child(self.panes)
        self.append(scroll)

        # Left: the prompt to read. The card's ``padded`` class supplies its
        # inner padding from Luma's card tokens, so no hand-set margins here.
        # An Adw.Clamp (Luma's own pattern for a reading column) centres the
        # block in the card; the sentence itself stays left-aligned.
        prompt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        prompt_box.append(title("Read this out loud"))
        self.prompt = TypeLabel(
            "The quick brown fox jumps over the lazy dog.", role="hero", wrap=True
        )
        self.prompt.set_hexpand(True)
        prompt_box.append(self.prompt)
        reading_width = MESSAGE_BUBBLE["max_width"]
        self.prompt_clamp = Adw.Clamp(
            maximum_size=reading_width, tightening_threshold=reading_width
        )
        self.prompt_clamp.set_child(prompt_box)
        prompt_card = Card(self.prompt_clamp)
        prompt_card.set_hexpand(True)
        self.panes.append(prompt_card)

        # Right: the idle Speak call to action, centred in the pane. A Box
        # ignores valign on its own axis, so an expanding Grid cell holds the
        # group and the group centres itself inside it on both axes. The mic is
        # an SVG loaded from the kit so it stays sharp at this large size.
        speak_slot = Gtk.Grid(hexpand=True, vexpand=True)
        speak_slot.set_column_homogeneous(True)
        speak_slot.set_row_homogeneous(True)
        self.speak = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=16,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
        )
        self.speak.append(svg_image("mic-vocal", 72))
        self.speak.append(Button("Speak", variant="key", on_click=self._speak))
        speak_slot.attach(self.speak, 0, 0, 1, 1)
        speech_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        speech_box.append(speak_slot)

        # Result sits on the bottom edge, centred horizontally: "Waiting" at
        # idle, the round's average score once one is available. hexpand stays
        # off so halign actually centres the labels in the card.
        result_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=4,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.END,
        )
        # The card's padded class already gives 14px; a Luma inset on top
        # lifts the score line off the bottom edge on every screen size.
        result_box.set_margin_bottom(INSET["card_padding"])
        result_title = title("Result")
        self.result = TypeLabel("Waiting", role="title-2")
        # TypeLabel's inner Gtk.Label is left-aligned by default; centre the
        # text itself, not just the box around it, for both idle and score.
        for label in (result_title, self.result):
            label.set_halign(Gtk.Align.CENTER)  # centre each TypeLabel in the line
            label.label.set_xalign(0.5)         # centre the words inside it
            label.label.set_justify(Gtk.Justification.CENTER)
        result_box.append(result_title)
        result_box.append(self.result)
        speech_box.append(result_box)
        speech_card = Card(speech_box)
        speech_card.set_hexpand(True)
        self.panes.append(speech_card)

    def _speak(self) -> None:
        """Start a capture; speech.py runs it and calls us back with the score."""
        if self._listening:
            return
        self._listening = True
        self.speak.set_visible(False)
        self.result.set_text("Listening")
        capture_round(self.prompt.get_text(), 30, self.set_result, self._capture_failed)

    def _capture_failed(self, message: str) -> None:
        self._listening = False
        self.result.set_text("Waiting")
        self.speak.set_visible(True)
        Toast.show(self.host, "Could not capture speech", kind="error")

    def set_result(self, score: int, heard: str) -> None:
        """Save the round, show its score, and refresh Home's history."""
        self._listening = False
        add_score(score, self.prompt.get_text(), heard, "basic", DEFAULT_MODEL)
        self.result.set_text(str(score))
        self.speak.set_visible(False)
        if self._on_scored is not None:
            self._on_scored()
