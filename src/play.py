#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Play: a five-sentence round, its feedback, and the Speak flow.

Audio capture and model inference live in speech.py and inference.py; the round
itself is the pure engine in round.py. This module only draws the page, runs the
60-second countdown, and feeds scores back into the engine. All round state
lives on the view, so a fold or width change never restarts a round.
"""

from __future__ import annotations

import uuid

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    PageHeader,
    ProgressLine,
    Toast,
    TypeLabel,
    VoiceClip,
)
from luma_appkit.lumaui_tokens import INSET, MESSAGE_BUBBLE  # noqa: E402

from inference import Recognizer
from models import challenger_by_id, files_for, local_path, sherpa_files
from preferences import load_preferences
from round import RoundEngine
from scoring import score_phrase
from scoring import marked_heard, simulate_listening, verdict
from speech import capture_round, clip_duration, clip_path, play_clip, stop_clip
from storage import add_score, best_score, load_scores
from ui import PAGE_INSET, PANE_GUTTER, centre_back_glyph, svg_image, title


class PlayView(Gtk.Box):
    """The play page: a reading pane, a round pane, and the Speak flow."""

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
        self._demo = False
        self._timer_id = 0
        self._home_timer_id = 0
        self._remaining = 0
        self._previous_best = best_score(load_scores())
        self.game = self._new_round()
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

        # Right: one of four states. The mic and Speak button at idle, a
        # countdown while listening, the heard text and coaching after each
        # sentence, then the round summary. A Stack keeps the current state on
        # screen without rebuilding the panes, so a fold change is invisible
        # to the round.
        speech_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

        tally_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, halign=Gtk.Align.CENTER
        )
        self.tally = TypeLabel("1 of 5", role="title-2")
        tally_row.append(self.tally)
        speech_box.append(tally_row)

        self.states = Gtk.Stack()
        self.states.set_hexpand(True)
        self.states.set_vexpand(True)
        speak_slot = Gtk.Grid(hexpand=True, vexpand=True)
        speak_slot.set_column_homogeneous(True)
        speak_slot.set_row_homogeneous(True)
        speak_slot.attach(self.states, 0, 0, 1, 1)

        self.speak = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=16,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
        )
        self.speak.append(svg_image("mic-vocal", 72))
        self.speak.append(Button("Speak", variant="key", on_click=self._speak))
        # The mic and the model are absent in Preview. A clearly labelled demo
        # path drives the same feedback with simulated (not invented) hearing:
        # the score is computed from the simulated words by the real scorer.
        self.speak.append(
            Button("Simulate (no mic)", variant="plain", on_click=self._simulate)
        )
        self.states.add_named(self.speak, "idle")

        listening = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=12,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
        )
        listening.append(title("Listening"))
        self.countdown = TypeLabel("60s", role="numeric")
        self.countdown.label.set_halign(Gtk.Align.CENTER)
        self.progress = ProgressLine(1.0, size="hero", label="Speech time left")
        listening.append(self.countdown)
        listening.append(self.progress)
        self.states.add_named(listening, "listening")

        feedback = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.heard_caption = title("Heard")
        self.heard = TypeLabel("", role="body", wrap=True)
        self.heard.set_hexpand(True)
        self.feedback_score = TypeLabel("", role="numeric")
        self.coaching_title = TypeLabel("", role="title-2")
        self.coaching = TypeLabel("", role="body", wrap=True)
        self.coaching.set_hexpand(True)
        self.next_button = Button("Next sentence", variant="key", on_click=self._next)
        feedback.append(self.heard_caption)
        feedback.append(self.heard)
        feedback.append(self.feedback_score)
        feedback.append(self.coaching_title)
        feedback.append(self.coaching)
        # Replay the real recording once it exists; the demo path has no clip.
        self.clip = VoiceClip(0.0, label="Last recording", on_toggle=self._toggle_clip)
        self.clip.set_visible(False)
        feedback.insert_child_after(self.clip, self.coaching)
        feedback.append(self.next_button)
        self.states.add_named(feedback, "feedback")

        summary = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=12,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
        )
        self.summary_title = TypeLabel("Round complete", role="title-1")
        self.summary_line = TypeLabel("", role="body", wrap=True)
        self.home_button = Button("Back to Home", variant="fill", on_click=self._home)
        summary.append(self.summary_title)
        summary.append(self.summary_line)
        summary.append(self.home_button)
        self.states.add_named(summary, "summary")
        speech_box.append(speak_slot)

        # Result sits on the bottom edge, centred horizontally: "Waiting" at
        # idle, the sentence score or the round average once one is available.
        # hexpand stays off so halign actually centres the labels in the card.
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

        self._render_sentence()

    def _new_round(self) -> RoundEngine:
        """A fresh round using the player's chosen languages and challenger."""
        prefs = load_preferences()
        self.model_label = self._model_label(prefs)
        self.recognizer = self._recognizer(prefs)
        return RoundEngine(
            languages=prefs.languages, round_id=f"r{uuid.uuid4().hex[:12]}"
        )

    @staticmethod
    def _model_label(prefs) -> str:
        chosen = challenger_by_id(prefs.challenger)
        if chosen is not None:
            return chosen.name
        return prefs.byo_repo or "custom"

    @staticmethod
    def _recognizer(prefs) -> Recognizer:
        chosen = challenger_by_id(prefs.challenger)
        if chosen is not None:
            names = files_for(chosen)
            return Recognizer(model_id=chosen.repo, files=names, label=chosen.name,
                              family=chosen.family, language=chosen.language)
        encoder, decoder, tokens = sherpa_files(prefs.byo_files)
        names = (encoder, decoder, tokens)
        return Recognizer(
            model_id=prefs.byo_repo,
            files=tuple(local_path(prefs.byo_repo, name) for name in names),
            label=prefs.byo_repo,
        )

    # ---- Round state ---------------------------------------------------

    def start_round(self) -> None:
        """Begin a new round when the player starts the game again."""
        self.suspend()
        self._previous_best = best_score(load_scores())
        self.game = self._new_round()
        self._listening = False
        self._demo = False
        self.clip.set_visible(False)
        self.result.set_text("Waiting")
        self.feedback_score.set_text("")
        self.heard.set_text("")
        self.coaching_title.set_text("")
        self.coaching.set_text("")
        self._render_sentence()
        self._show("idle")

    def _render_sentence(self) -> None:
        phrase = self.game.current_phrase
        self.prompt.set_text(phrase.text if phrase else "Round complete")
        self.tally.set_text(f"{self.game.position} of {self.game.size}")

    def _show(self, name: str) -> None:
        self.states.set_visible_child_name(name)

    def _speak(self) -> None:
        """Start a capture; speech.py runs it and calls us back with the score."""
        if self._listening:
            return
        phrase = self.game.current_phrase
        if phrase is None:
            return
        self._listening = True
        self._demo = False
        self._show("listening")
        self.result.set_text("Listening")
        self._start_countdown()
        capture_round(phrase.text, self.game.time_limit_seconds,
                      self.set_result, self._capture_failed, recognizer=self.recognizer)

    def _simulate(self) -> None:
        """Preview path: simulate hearing, then score with the real scorer."""
        if self._listening:
            return
        phrase = self.game.current_phrase
        if phrase is None:
            return
        self._demo = True
        heard = simulate_listening(phrase.text, 0.4)
        self.set_result(score_phrase(phrase.text, heard)["score"], heard)

    def _capture_failed(self, message: str) -> None:
        if not self._listening:
            return
        self._listening = False
        self._stop_countdown()
        self.result.set_text("Waiting")
        self._show("idle")
        Toast.show(self.host, f"Could not capture speech: {message}", kind="error")

    def set_result(self, score: int, heard: str) -> None:
        """Save the attempt, show its feedback, and wait for the next sentence."""
        if not self._listening and not self._demo:
            return
        self._listening = False
        self._stop_countdown()
        phrase = self.game.current_phrase
        if phrase is None:
            return
        add_score(score, self.prompt.get_text(), heard, "basic", self.model_label,
                  language=phrase.language, level=phrase.level, round_id=self.game.round_id)
        self.result.set_text(str(score))
        self.feedback_score.set_text(f"{score} / 100")
        words = marked_heard(phrase.text, heard)
        self._set_marked_heard(words)
        stop_clip()
        if not self._demo and clip_path().is_file():
            self.clip.duration = clip_duration(clip_path())
            self.clip.set_position(0)
            self.clip.set_visible(True)
        else:
            self.clip.set_visible(False)
        heading, description = verdict(score)
        self.coaching_title.set_text(heading)
        self.coaching.set_text(description)
        self.heard_caption.set_text("Heard (demo)" if self._demo else "Heard")
        self.next_button.set_label_text(
            "See round summary" if self.game.is_complete else "Next sentence"
        )
        self._demo = False
        self.game.record(heard, score)
        self._show("feedback")
        if self._on_scored is not None:
            self._on_scored()

    def _set_marked_heard(self, words: list[tuple[str, bool]]) -> None:
        """Underline misheard words using Pango attributes, not custom colours."""
        text = " ".join(word for word, _ in words)
        attributes = Pango.AttrList()
        position = 0
        for index, (word, bad) in enumerate(words):
            if bad:
                start = len(text[:position].encode("utf-8"))
                stop = start + len(word.encode("utf-8"))
                underline = Pango.attr_underline_new(Pango.Underline.ERROR)
                underline.start_index = start
                underline.end_index = stop
                attributes.insert(underline)
            position += len(word) + (1 if index < len(words) - 1 else 0)
        self.heard.set_text(text or "(nothing heard)")
        self.heard.label.set_attributes(attributes)

    def _toggle_clip(self, playing: bool) -> None:
        if playing:
            play_clip(str(clip_path()), on_end=self._clip_ended)
        else:
            stop_clip()

    def _clip_ended(self) -> None:
        self.clip.set_playing(False)

    def _next(self) -> None:
        """Advance to the next sentence, or show the round summary."""
        if self.game.is_complete:
            self._finish_round()
            return
        self._render_sentence()
        self.result.set_text("Waiting")
        self.feedback_score.set_text("")
        self.heard.set_text("")
        self.coaching_title.set_text("")
        self.coaching.set_text("")
        self._show("idle")

    def _finish_round(self) -> None:
        summary = self.game.summary()
        self.summary_line.set_text(
            f"Average {summary['average']} / 100 · "
            f"{summary['clears']} of {summary['count']} clear. "
            + ("The next level is open."
               if summary["passed"] else "A passing round opens the next level.")
        )
        message = "Round scored · New best" if summary["best"] > self._previous_best else "Round scored"
        Toast.show(self.host, message, kind="saved")
        self.result.set_text("Round complete")
        self._show("summary")
        self._home_timer_id = GLib.timeout_add_seconds(4, self._auto_home)

    def _auto_home(self) -> bool:
        self._home_timer_id = 0
        self.trail.back()
        return False

    def _home(self) -> None:
        self.suspend()
        self.trail.back()

    def suspend(self) -> None:
        """Stop live timers when the player leaves the play page early."""
        stop_clip()
        self._stop_countdown()
        if self._home_timer_id:
            GLib.source_remove(self._home_timer_id)
            self._home_timer_id = 0
        if self._listening:
            # A late capture callback is ignored now that _listening is false.
            self._listening = False
            self.result.set_text("Waiting")
            self._show("idle")

    # ---- 60-second countdown -------------------------------------------

    def _start_countdown(self) -> None:
        self._stop_countdown()
        self._remaining = self.game.time_limit_seconds
        self._render_countdown()
        self._timer_id = GLib.timeout_add_seconds(1, self._tick)

    def _stop_countdown(self) -> None:
        if self._timer_id:
            GLib.source_remove(self._timer_id)
            self._timer_id = 0

    def _render_countdown(self) -> None:
        limit = self.game.time_limit_seconds
        self.countdown.set_text(f"{self._remaining}s")
        self.progress.set_fraction(self._remaining / limit if limit else 0.0)

    def _tick(self) -> bool:
        self._remaining -= 1
        self._render_countdown()
        if self._remaining <= 0:
            self._timer_id = 0
            self._capture_failed("Time is up")
            return False
        return True
