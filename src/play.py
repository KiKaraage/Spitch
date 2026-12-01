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
from luma_appkit.lumaui_tokens import MESSAGE_BUBBLE  # noqa: E402

from inference import Recognizer
from models import challenger_by_id, files_for, local_path, sherpa_files
from modes import ModeChoice, challenge_target
from preferences import load_preferences
from round import RoundEngine, RETRY_LIMIT, RETRY_PENALTY, summary_note
from scoring import score_phrase
from scoring import marked_heard, simulate_listening, verdict
from speech import capture_round, clip_duration, clip_path, play_clip, stop_clip
from speech import CaptureControl, level_fraction
from storage import add_score, best_score, load_scores
from ui import PAGE_INSET, ScoreWash, centre_back_glyph, centred_type, mic_art, title

METER_BARS = 10          # one LED per step of the measured peak
METER_TICK_MS = 80       # GTK-side refresh of the meter's bars
DEMO_TICK_MS = 120       # labelled simulation, so the bars can be seen in Preview
DEMO_TICKS = 9
# A short transport and a narrow feedback column: neither spans the whole pane.
PLAYER_MAX_WIDTH = 420
FEEDBACK_MAX_WIDTH = 420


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
        self._retrying = False
        self._penalised = False
        self._timer_id = 0
        self._home_timer_id = 0
        self._meter_id = 0
        self._demo_tick_id = 0
        self._demo_step = 0
        self._control = None
        self._demo_phrase = None
        self._remaining = 0
        self._previous_best = best_score(load_scores())
        self.choice = ModeChoice()
        self.game = self._new_round()
        self.set_margin_top(PAGE_INSET)
        # Header row: trail/back on the left, Result + score on the right edge
        # PageHeader is a vertical box (bar + optional phone meta); it takes the
        # available width so the result hugs the right edge.
        header_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        header_row.set_margin_start(PAGE_INSET)
        header_row.set_margin_end(PAGE_INSET)
        header_row.set_valign(Gtk.Align.CENTER)
        self.header = PageHeader(self.trail)
        self.header.set_hexpand(True)
        self.header.set_halign(Gtk.Align.FILL)
        centre_back_glyph(self.header)
        header_row.append(self.header)

        self.result_title = title("Result")
        self.result = TypeLabel("Waiting", role="title-2")
        # Right edge, side-by-side: "Result 85" / "Result Waiting"
        result_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=6,
            halign=Gtk.Align.END, valign=Gtk.Align.CENTER,
        )
        result_box.append(self.result_title)
        result_box.append(self.result)
        header_row.append(result_box)
        self.append(header_row)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        # A phone gives the reading pane less height than the round pane: the
        # round has four states, so it needs the room. This ratio keeps every
        # state inside the viewport with no page scroll. A fold or desktop
        # switches back to equal halves side by side (see _pane_shape).
        self.panes = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=12,
            homogeneous=False,
        )
        self.panes.set_margin_top(PAGE_INSET + 4)   # top inset, nothing cropped
        self.panes.set_margin_bottom(12)
        self.panes.set_margin_start(PAGE_INSET)
        self.panes.set_margin_end(PAGE_INSET)
        self.panes.connect("notify::orientation", self._pane_shape)
        scroll.set_child(self.panes)
        self.append(scroll)

        # Left: the prompt to read. The card's ``padded`` class supplies its
        # inner padding from Luma's card tokens, so no hand-set margins here.
        # An Adw.Clamp (Luma's own pattern for a reading column) centres the
        # block in the card; both lines are centred on the card too.
        prompt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        prompt_box.set_valign(Gtk.Align.CENTER)
        prompt_box.set_halign(Gtk.Align.CENTER)
        # Inset inside the card so the first line is never flush with its top
        # edge, even when the block is centred in a short pane.
        prompt_box.set_margin_top(PAGE_INSET)
        prompt_box.set_margin_bottom(PAGE_INSET)
        prompt_box.append(centred_type("Read this out loud", "label"))
        self.prompt = centred_type(
            "The quick brown fox jumps over the lazy dog.", role="hero"
        )
        self.prompt.set_hexpand(True)
        prompt_box.append(self.prompt)
        # Sentence counter lives under the prompt, in the same centred column.
        self.tally = TypeLabel("1 of 5", role="title-2")
        self.tally.set_halign(Gtk.Align.CENTER)
        self.tally.label.set_xalign(0.5)
        prompt_box.append(self.tally)
        # In Mismatch this shows "Spelling: ..." only after transcription
        self.prompt_spelling = centred_type("", "title-2", wrap=True)
        self.prompt_spelling.set_visible(False)
        prompt_box.append(self.prompt_spelling)
        reading_width = MESSAGE_BUBBLE["max_width"]
        self.prompt_clamp = Adw.Clamp(
            maximum_size=reading_width, tightening_threshold=reading_width
        )
        self.prompt_clamp.set_child(prompt_box)
        self.prompt_clamp.set_vexpand(True)
        self.prompt_card = Card(self.prompt_clamp)
        self.prompt_card.set_hexpand(True)
        self.prompt_card.set_vexpand(False)
        self.prompt_card.set_size_request(-1, 220)  # phone: about 40% of the panes
        self.panes.append(self.prompt_card)

        # Right: one of four states. The mic and Speak button at idle, a
        # countdown while listening, the heard text and coaching after each
        # sentence, then the round summary. A Stack keeps the current state on
        # screen without rebuilding the panes, so a fold change is invisible
        # to the round.
        speech_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)

        self.states = Gtk.Stack()
        # Only the visible state contributes its height. With the default
        # homogeneous stack the tallest hidden state inflated the whole page.
        self.states.set_vhomogeneous(False)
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
        self.speak.append(mic_art(72))
        self.speak.set_spacing(10)
        self.speak.append(Button("Speak", variant="key", on_click=self._speak))
        self.states.add_named(self.speak, "idle")

        listening = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER,
        )
        # No separate "Listening" heading: the countdown and the caption say
        # the same thing, and dropping a line keeps this state inside the pane.
        self.countdown = TypeLabel("60s", role="numeric")
        self.countdown.label.set_halign(Gtk.Align.CENTER)
        # LumaUI has no live input-level part, so these are plain GTK LevelBars
        # with the theme's own colour: no LumaUI part is restyled or imitated.
        # Each bar shows one step of the same measured peak, left to right. The
        # bars are presentation only; the caption below carries the same level
        # as words so the meter does not depend on colour or motion.
        self.meter_caption = title("Mic level")
        self.meter_caption.set_halign(Gtk.Align.CENTER)
        self.meter_caption.label.set_xalign(0.5)
        self.meter = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=4, halign=Gtk.Align.CENTER,
        )
        self.meter.set_accessible_role(Gtk.AccessibleRole.METER)
        self.meter_bars = []
        for _ in range(METER_BARS):
            bar = Gtk.LevelBar(
                min_value=0.0, max_value=1.0,
                orientation=Gtk.Orientation.VERTICAL,
            )
            bar.set_size_request(12, 40)
            bar.set_can_target(False)
            bar.set_accessible_role(Gtk.AccessibleRole.PRESENTATION)
            self.meter.append(bar)
            self.meter_bars.append(bar)
        self.done_button = Button("Done", variant="fill", on_click=self._done)
        self.progress = ProgressLine(1.0, size="hero", label="Speech time left")
        listening.append(self.countdown)
        listening.append(self.meter_caption)
        listening.append(self.meter)
        listening.append(self.done_button)
        listening.append(self.progress)
        self.states.add_named(listening, "listening")

        # One centred column in a clamp, over a tone-tinted dot field. Neither
        # the recording nor the buttons span the whole pane: the clip has its
        # own shorter clamp and the buttons are as wide as their words.
        feedback = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8,
            valign=Gtk.Align.CENTER,
        )
        # Right breathing room for the result text / wash edge (screenshot was tight)
        feedback.set_margin_end(PAGE_INSET + 4)
        feedback.set_margin_start(PAGE_INSET)
        self.heard_caption = centred_type("Heard", "label")
        self.heard = centred_type("", "title-1", wrap=True)
        # The score is the result: the same hero role and centring as the prompt.
        self.feedback_score = centred_type("", "hero")
        self.coaching_title = centred_type("", "title-2")
        self.coaching = centred_type("", "body", wrap=True)
        # Replay the real recording once it exists; the demo path has no clip.
        self.clip = VoiceClip(0.0, label="Last recording", on_toggle=self._toggle_clip)
        self.clip.set_visible(False)
        self.player_clamp = Adw.Clamp(
            maximum_size=PLAYER_MAX_WIDTH, tightening_threshold=PLAYER_MAX_WIDTH,
            halign=Gtk.Align.CENTER,
        )
        self.player_clamp.set_child(self.clip)
        self.next_button = Button("Next sentence", variant="key", on_click=self._next)
        self.retry_button = Button("Retry", variant="fill", on_click=self._retry)
        self.retry_button.set_visible(False)
        actions = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8,
            halign=Gtk.Align.CENTER,
        )
        actions.append(self.retry_button)
        actions.append(self.next_button)
        self.retry_notice = centred_type("", "label", wrap=True)
        self.retry_notice.set_visible(False)
        for item in (self.heard_caption, self.heard, self.feedback_score,
                     self.coaching_title, self.coaching, self.player_clamp):
            feedback.append(item)
        feedback.append(actions)
        feedback.append(self.retry_notice)
        feedback_column = Adw.Clamp(
            maximum_size=FEEDBACK_MAX_WIDTH,
            tightening_threshold=FEEDBACK_MAX_WIDTH,
            halign=Gtk.Align.CENTER, valign=Gtk.Align.FILL,
        )
        feedback_column.set_child(feedback)
        # Feedback content only — wash lives on the overlay behind the whole stack
        self.states.add_named(feedback_column, "feedback")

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
        # Wash sits behind all states: faint accent before transcript, strong
        # tone-tinted after (green/amber/red). summary hides it.
        self.score_wash = ScoreWash()
        speech_overlay = Gtk.Overlay(hexpand=True, vexpand=True)
        speech_overlay.set_child(self.score_wash)
        speech_overlay.add_overlay(speak_slot)
        speech_box.append(speech_overlay)
        self.speech_card = Card(speech_box)
        self.speech_card.set_hexpand(True)
        self.speech_card.set_vexpand(True)
        self.panes.append(self.speech_card)

        self._pane_shape()
        self._render_sentence()

    def _pane_shape(self, *_args) -> None:
        """A phone gives the round more room; a fold or desktop splits evenly."""
        horizontal = self.panes.get_orientation() == Gtk.Orientation.HORIZONTAL
        self.panes.set_homogeneous(horizontal)
        self.prompt_card.set_vexpand(horizontal)
        self.prompt_card.set_size_request(-1, -1 if horizontal else 220)
        self.speech_card.set_vexpand(True)

    def _new_round(self) -> RoundEngine:
        """A fresh round using the player's chosen languages and challenger."""
        prefs = load_preferences()
        self.model_label = self._model_label(prefs)
        self.recognizer = self._recognizer(prefs)
        return RoundEngine(
            languages=(self.choice.language_a,), round_id=f"r{uuid.uuid4().hex[:12]}"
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

    def start_round(self, choice=None) -> None:
        """Begin a new round with the choice committed by the start gate."""
        if choice is not None:
            self.choice = choice
        self.suspend()
        self._previous_best = best_score(load_scores())
        self.game = self._new_round()
        self._listening = False
        self._demo = False
        self._retrying = False
        self._penalised = False
        self.clip.set_visible(False)
        self.result.set_text("Waiting")
        self._clear_feedback()
        self._render_sentence()
        self._show("idle")

    def _render_sentence(self) -> None:
        phrase = self.game.current_phrase
        self.prompt.set_text(phrase.text if phrase else "Round complete")
        self.tally.set_text(f"{self.game.position} of {self.game.size}")
        # Spelling is revealed after transcription, in the left prompt card.
        self.prompt_spelling.set_text("")
        self.prompt_spelling.set_visible(False)

    def _show(self, name: str) -> None:
        # Wash: faint accent for idle/listening, strong tinted for feedback,
        # hidden for summary.
        if name == "summary":
            self.score_wash.hide()
        elif name == "feedback":
            pass  # reveal() is called by set_result()
        elif name == "listening":
            self.score_wash.show_listening()
        else:
            self.score_wash.show_idle()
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
        self.meter_caption.set_text("Mic level")
        self._start_countdown()
        # The control carries the live level and lets Done end the turn early.
        self._control = CaptureControl()
        self._start_meter()
        capture_round(challenge_target(phrase, self.choice), self.game.time_limit_seconds,
                      self.set_result, self._capture_failed, recognizer=self.recognizer,
                      control=self._control)

    def _simulate(self) -> None:
        """Preview path: simulate hearing, then score with the real scorer."""
        if self._listening:
            return
        phrase = self.game.current_phrase
        if phrase is None:
            return
        self._demo = True
        self._listening = True
        self._demo_phrase = phrase
        self._demo_step = 0
        self._show("listening")
        self.result.set_text("Simulating")
        self.meter_caption.set_text("Mic level (simulated)")
        self._render_meter(0.0)
        self._demo_tick_id = GLib.timeout_add(DEMO_TICK_MS, self._tick_demo)

    def _tick_demo(self) -> bool:
        """Move the labelled demo bars, then run the real scorer on fake words."""
        if not self._demo:
            self._demo_tick_id = 0
            return False
        self._render_meter(self._demo_pattern(self._demo_step))
        self._demo_step += 1
        if self._demo_step >= DEMO_TICKS:
            self._demo_tick_id = 0
            phrase = self._demo_phrase
            target = challenge_target(phrase, self.choice)
            heard = simulate_listening(target, 0.4)
            self.set_result(score_phrase(target, heard)["score"], heard)
            return False
        return True

    @staticmethod
    def _demo_pattern(step: int) -> float:
        """A fixed, visibly moving pattern for the clearly labelled demo path."""
        wave = (0.15, 0.32, 0.55, 0.78, 0.92, 0.66, 0.40, 0.22, 0.10)
        return wave[step % len(wave)]

    # ---- Headless demo states --------------------------------------------

    def show_demo(self, state: str) -> None:
        """Paint one named play state without a mic and without saving a score."""
        self.start_round()
        if state == "play":
            return
        if state == "play-listening":
            self._demo = True
            self._listening = True
            self._show("listening")
            self.result.set_text("Demo · simulating")
            self.meter_caption.set_text("Mic level (simulated)")
            self._render_meter(self._demo_pattern(4))
            return
        if state == "play-error":
            self._demo = True
            self._listening = True
            self._capture_failed("Demo: no microphone")
            self.result.set_text("Demo · waiting")
            self.meter_caption.set_text("Mic level (demo)")
            return
        if state in ("play-feedback", "play-summary"):
            self._demo_feedback()
            if state == "play-summary":
                self._demo_summary()

    def _demo_feedback(self) -> None:
        """Score simulated words with the real scorer, but do not save them."""
        phrase = self.game.current_phrase
        if phrase is None:
            return
        self._listening = True
        self._demo = True
        target = challenge_target(phrase, self.choice)
        heard = simulate_listening(target, 0.4)
        self.set_result(score_phrase(target, heard)["score"], heard, save=False)

    def _demo_summary(self) -> None:
        """Fill the remaining demo sentences, then show an in-memory summary."""
        while not self.game.is_complete and self.game.current_phrase is not None:
            self._demo_feedback()
            if not self.game.is_complete:
                self._next()
        summary = self.game.summary()
        self.summary_line.set_text(
            f"Demo · Average {summary['average']} / 100 · "
            f"{summary['clears']} of {summary['count']} clear. "
            + summary_note(summary)
        )
        self.result.set_text("Round complete")
        self._show("summary")

    def _done(self) -> None:
        """Finish the current sentence early, through the same scoring path."""
        if not self._listening or self._control is None:
            return
        self._control.finish()
        self._stop_countdown()
        self.result.set_text("Done")
        self.meter_caption.set_text("Mic level · ending")

    # ---- Live mic meter -------------------------------------------------

    def _render_meter(self, fraction: float) -> None:
        lit = fraction * len(self.meter_bars)
        for index, bar in enumerate(self.meter_bars):
            bar.set_value(min(1.0, max(0.0, lit - index)))
        if self._demo:
            # The simulated state keeps its own honest "(simulated)" caption.
            return
        level = "quiet" if fraction < 0.15 else "speaking" if fraction < 0.7 else "loud"
        caption = f"Mic level · {level}"
        if self.meter_caption.get_text() != caption:
            self.meter_caption.set_text(caption)

    def _start_meter(self) -> None:
        self._stop_meter()
        self._render_meter(0.0)
        self._meter_id = GLib.timeout_add(METER_TICK_MS, self._tick_meter)

    def _stop_meter(self) -> None:
        if self._meter_id:
            GLib.source_remove(self._meter_id)
            self._meter_id = 0
        self._render_meter(0.0)

    def _tick_meter(self) -> bool:
        if self._control is None or not self._listening:
            self._meter_id = 0
            return False
        self._render_meter(level_fraction(self._control.db))
        if self._control.done:
            # Recording ended (voice then quiet, or Done); transcription still
            # runs, so stop the clock before it can call the turn a timeout.
            self._meter_id = 0
            self._stop_countdown()
            self.result.set_text("Done")
            self.meter_caption.set_text("Mic level · ending")
            return False
        return True

    def _stop_demo(self) -> None:
        if self._demo_tick_id:
            GLib.source_remove(self._demo_tick_id)
            self._demo_tick_id = 0
        self._render_meter(0.0)

    def _capture_failed(self, message: str) -> None:
        if not self._listening:
            return
        self._listening = False
        self._stop_countdown()
        self._stop_meter()
        self._stop_demo()
        self.meter_caption.set_text("Mic level")
        self.result.set_text("Waiting")
        self._show("idle")
        Toast.show(self.host, f"Could not capture speech: {message}", kind="error")

    def set_result(self, score: int, heard: str, *, save: bool = True) -> None:
        """Save a scored attempt, show its feedback, and wait for the next move.

        ``save=False`` is the headless demo path: the scorer still runs, but a
        simulated result must never enter the player's saved record. A retry
        replaces this sentence's round score; Records still keeps both tries.
        """
        if not self._listening and not self._demo:
            return
        self._listening = False
        self._stop_countdown()
        self._stop_meter()
        self._stop_demo()
        self.meter_caption.set_text("Mic level")
        retrying = self._retrying
        phrase = self.game.current_phrase
        if retrying:
            # The last sentence can be retried too: open_for_retry() left the
            # round incomplete for this attempt, and retry() closes it again.
            attempt = self.game.retry(heard, score)
            score = attempt.score
            phrase = attempt.phrase
            self._retrying = False
            self._penalised = self.game.retries_used >= RETRY_LIMIT
        if phrase is None:
            return
        if not save:
            self._demo = True  # keep the "Heard (demo)" label after the redraw
        if not retrying:
            self.game.record(heard, score)
            self._penalised = False
        if save:
            add_score(score, self.prompt.get_text(), heard, "basic", self.model_label,
                      language=phrase.language, level=phrase.level, round_id=self.game.round_id)
        self.result.set_text(str(score))
        self.feedback_score.set_text(f"{score} / 100")
        target = challenge_target(phrase, self.choice)
        words = marked_heard(target, heard)
        self._set_marked_heard(words)
        # In Mismatch, reveal the latin spelling after recording in the left
        # prompt card — never before recording.
        if getattr(self.choice, "mode", "echo") == "mismatch":
            spelling = getattr(phrase, "spelling", "") or ""
            if spelling.strip() and spelling.strip() != phrase.text.strip():
                self.prompt_spelling.set_text(f"Spelling: {spelling}")
                self.prompt_spelling.set_visible(True)
            else:
                self.prompt_spelling.set_text("")
                self.prompt_spelling.set_visible(False)
        else:
            self.prompt_spelling.set_text("")
            self.prompt_spelling.set_visible(False)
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
        offer, final = self.game.retry_offer(score)
        if offer and final:
            self.retry_notice.set_text(
                f"Last retry: {RETRY_PENALTY} points will be taken off."
            )
        elif self._penalised:
            self.retry_notice.set_text(
                f"{RETRY_PENALTY} points taken off for the last retry."
            )
        else:
            self.retry_notice.set_text("")
        self.retry_notice.set_visible(bool(self.retry_notice.get_text()))
        self.retry_button.set_visible(offer)
        self.score_wash.set_score(score)
        self.score_wash.reveal()
        self._demo = False
        self._show("feedback")
        if save and self._on_scored is not None:
            self._on_scored()

    def _clear_feedback(self) -> None:
        """Clear the per-attempt lines before a retry or the next sentence."""
        self.feedback_score.set_text("")
        self.heard.set_text("")
        self.heard.label.set_attributes(Pango.AttrList())
        self.prompt_spelling.set_text("")
        self.prompt_spelling.set_visible(False)
        self.coaching_title.set_text("")
        self.coaching.set_text("")
        self.retry_notice.set_text("")
        self.retry_notice.set_visible(False)
        self.retry_button.set_visible(False)
        self.clip.set_visible(False)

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

    def _retry(self) -> None:
        """Try the same sentence again; its next score replaces this attempt."""
        self.game.open_for_retry()
        self._retrying = True
        self._penalised = False
        self.result.set_text("Waiting")
        self._clear_feedback()
        self._show("idle")

    def _next(self) -> None:
        """Advance to the next sentence, or show the round summary."""
        if self.game.is_complete:
            self._finish_round()
            return
        self._render_sentence()
        self.result.set_text("Waiting")
        self._penalised = False
        self._clear_feedback()
        self._show("idle")

    def _finish_round(self) -> None:
        summary = self.game.summary()
        self.summary_line.set_text(
            f"Average {summary['average']} / 100 · "
            f"{summary['clears']} of {summary['count']} clear. "
            + summary_note(summary)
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
        self._stop_meter()
        self._stop_demo()
        self.meter_caption.set_text("Mic level")
        if self._home_timer_id:
            GLib.source_remove(self._home_timer_id)
            self._home_timer_id = 0
        if self._listening:
            # A late capture callback is ignored now that _listening is false.
            if self._control is not None:
                self._control.finish()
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
