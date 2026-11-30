#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Spitch — a small game for a clearer voice.

You read a phrase out loud. A speech-to-text model on this device writes down
what it heard. The closer it got, the clearer you spoke. Play again to beat
your best score. Built with LumaUI (Luma's toolkit on GTK 4).
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    AppWindow,
    Card,
    Command,
    CommandGroup,
    CommandRegistry,
    Island,
    StatusBar,
    Toolbar,
    TypeLabel,
    install_appkit,
)

from scoring import score_phrase, simulate_listening, verdict  # noqa: E402
from sentences import BANKS, LENGTHS, pick_phrase  # noqa: E402
from speech import DEFAULT_MODEL, Recognizer, record_wav  # noqa: E402
from storage import add_score, best_score, clear_scores, data_dir, load_scores  # noqa: E402

APP_ID = "io.github.kikaraage.Spitch"


def section(label: str) -> TypeLabel:
    return TypeLabel(label, role="label")


def note(text: str) -> TypeLabel:
    label = TypeLabel(text, role="caption", wrap=True)
    label.set_hexpand(True)
    return label


class SpitchWindow(AppWindow):
    def __init__(self, application: Adw.Application) -> None:
        commands = CommandRegistry((
            CommandGroup(None, (
                Command("round.new", "New phrase", self.new_phrase,
                        icon="document-new-symbolic", shortcut=("Ctrl", "N")),
                Command("scores.clear", "Clear scores", self.clear_scores,
                        icon="user-trash-symbolic", destructive=True),
                Command("demo.simulate", "Simulate listening", self.on_simulate,
                        icon="audio-input-microphone-symbolic"),
            )),
            CommandGroup(None, (
                Command("application.quit", "Quit Spitch", application.quit,
                        shortcut=("Ctrl", "Q")),
            )),
        ))
        super().__init__(
            application=application,
            app_id=APP_ID,
            title="Spitch",
            icon_name=APP_ID,
            commands=commands,
            subtitle="a game for a clearer voice",
            size_class="regular",
            minimum_width=360,
            minimum_height=294,
        )

        self.length = "basic"
        self.phrase = ""
        self.recognizer = Recognizer(DEFAULT_MODEL)
        self.scores = load_scores()
        self._recording = False

        self._build_interface()
        self.new_phrase()
        self.refresh_history()
        self._set_status(self.recognizer.status())

    # ---- Interface -----------------------------------------------------
    def _build_interface(self) -> None:
        content = Island()
        toolbar = Toolbar()
        toolbar.append(TypeLabel("Spitch", role="title-1", weight=700))
        self.best_label = TypeLabel("", role="numeric")
        toolbar.append(self.best_label)
        content.append(toolbar)

        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.columns = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        scroll.set_child(self.columns)
        content.append(scroll)

        # The game comes first so the phrase is what you see on opening.
        game = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, hexpand=True)
        side = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.columns.append(game)
        self.columns.append(side)

        # The phrase ---------------------------------------------------------
        phrase_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        phrase_box.append(section("Read this out loud"))
        self.phrase_label = TypeLabel("", role="hero", wrap=True)
        self.phrase_label.set_hexpand(True)
        phrase_box.append(self.phrase_label)
        again = Gtk.Button(label="New phrase")
        again.set_halign(Gtk.Align.START)
        again.set_action_name("app.round-new")
        phrase_box.append(again)
        game.append(Card(phrase_box))

        # Result — right under the phrase so it is seen without scrolling.
        self.result_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.result_card = Card(self.result_box)
        self.score_label = TypeLabel("—", role="numeric")
        self.verdict_label = TypeLabel("Play a round to see your clarity score", role="title-2")
        self.heard_label = TypeLabel("", role="body", wrap=True)
        self.heard_label.set_hexpand(True)
        self.result_box.append(section("Clarity score"))
        self.result_box.append(self.score_label)
        self.result_box.append(self.verdict_label)
        self.result_box.append(self.heard_label)
        game.append(self.result_card)

        # Speak + status ------------------------------------------------------
        speak = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.speak_button = Gtk.Button(label="Tap to speak for 5 seconds")
        self.speak_button.add_css_class("suggested-action")
        self.speak_button.connect("clicked", lambda _b: self.on_speak())
        speak.append(self.speak_button)
        self.status_bar = StatusBar()
        self.status_label = self.status_bar.append_text("")
        speak.append(self.status_bar)
        game.append(Card(speak))

        # Demo path -----------------------------------------------------------
        demo = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        demo.append(section("No mic here? Type what the model heard"))
        self.demo_entry = Gtk.Entry(placeholder_text="e.g. she sells seashells by the seashore")
        self.demo_entry.connect("activate", lambda _e: self.on_demo_score())
        demo.append(self.demo_entry)
        demo_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        score_it = Gtk.Button(label="Score it")
        score_it.connect("clicked", lambda _b: self.on_demo_score())
        simulate = Gtk.Button(label="Simulate listening")
        simulate.connect("clicked", lambda _b: self.on_simulate())
        demo_row.append(score_it)
        demo_row.append(simulate)
        demo.append(demo_row)
        game.append(Card(demo))

        # Difficulty + model -------------------------------------------------
        setup = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        setup.append(section("Difficulty"))
        self.length_buttons: dict[str, Gtk.ToggleButton] = {}
        length_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        first: Gtk.ToggleButton | None = None
        for key in LENGTHS:
            toggle = Gtk.ToggleButton(label=BANKS[key]["label"])
            if first is not None:
                toggle.set_group(first)
            else:
                first = toggle
            toggle.set_active(key == self.length)
            toggle.connect("toggled", self._on_length_toggled, key)
            self.length_buttons[key] = toggle
            length_row.append(toggle)
        setup.append(length_row)

        setup.append(section("Speech model (Hugging Face: publisher/model)"))
        model_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.model_entry = Gtk.Entry(text=DEFAULT_MODEL, hexpand=True)
        self.model_entry.set_input_purpose(Gtk.InputPurpose.FREE_FORM)
        self.model_entry.connect("activate", lambda _e: self.apply_model())
        model_button = Gtk.Button(label="Use model")
        model_button.connect("clicked", lambda _b: self.apply_model())
        model_row.append(self.model_entry)
        model_row.append(model_button)
        setup.append(model_row)
        setup.append(note("Smaller models are faster but hear less well — a harder game. Audio never leaves this device."))
        side.append(Card(setup))

        # History -------------------------------------------------------------
        history = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        history.append(section("Your progress"))
        self.average_label = note("No scores yet.")
        history.append(self.average_label)
        self.history_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.history_list.add_css_class("boxed-list")
        history.append(Gtk.ScrolledWindow(child=self.history_list, vexpand=True))
        side.append(Card(history))

        # One layout, two columns on a wide window, one column on a phone.
        wide = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("min-width: 820sp"))
        wide.add_setter(self.columns, "orientation", Gtk.Orientation.HORIZONTAL)
        self.add_breakpoint(wide)

        self.set_body(content)

    def _on_length_toggled(self, toggle: Gtk.ToggleButton, key: str) -> None:
        if toggle.get_active():
            self.set_length(key)

    # ---- State ----------------------------------------------------------
    def _set_status(self, text: str) -> None:
        self.status_label.set_label(text)

    def new_phrase(self) -> None:
        self.phrase = pick_phrase(self.length, self.phrase)
        self.phrase_label.set_text(self.phrase)
        self.score_label.set_text("—")
        self.verdict_label.set_text("Play a round to see your clarity score")
        self.heard_label.set_text("")
        self._set_status("Ready when you are.")

    def set_length(self, key: str) -> None:
        if key not in LENGTHS or key == self.length:
            return
        self.length = key
        toggle = self.length_buttons.get(key)
        if toggle is not None and not toggle.get_active():
            toggle.set_active(True)
        self.new_phrase()

    def apply_model(self) -> None:
        model_id = self.model_entry.get_text().strip().strip("/")
        if not model_id or "/" not in model_id:
            self._set_status("Use a Hugging Face id like Xenova/whisper-tiny.en")
            return
        self.recognizer = Recognizer(model_id)
        self._set_status(f"Model set to {model_id}.")
        self._set_status(self.recognizer.status())

    def finish_round(self, heard: str) -> None:
        result = score_phrase(self.phrase, heard)
        score = result["score"]
        title, description = verdict(score)
        previous_best = best_score(self.scores)

        self.scores = add_score(
            score=score,
            phrase=self.phrase,
            heard=heard,
            length=self.length,
            model=self.recognizer.model_id,
        )

        self.score_label.set_text(f"{score} / 100")
        self.verdict_label.set_text(title)
        self.heard_label.set_text(f"Heard: “{heard or '(nothing)'}” — {description}")
        self.refresh_history()
        if previous_best and score > previous_best:
            self._set_status(f"New best! +{score - previous_best} points.")

    def refresh_history(self) -> None:
        self.best_label.set_text(str(best_score(self.scores)) if self.scores else "—")
        recent = self.scores[-10:]
        if recent:
            average = round(sum(s["score"] for s in recent) / len(recent))
            self.average_label.set_text(f"Last {len(recent)} rounds · average {average}/100")
        else:
            self.average_label.set_text("No scores yet. Play a round to start your streak.")

        self.history_list.remove_all()
        for item in reversed(self.scores[-20:]):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.set_margin_top(8)
            row.set_margin_bottom(8)
            row.set_margin_start(12)
            row.set_margin_end(12)
            details = TypeLabel(
                f"{BANKS.get(item['length'], {}).get('label', item['length'])} · "
                f"{item['model'].split('/')[-1]}",
                role="caption", wrap=True,
            )
            details.set_hexpand(True)
            row.append(details)
            row.append(TypeLabel(str(item["score"]), role="numeric"))
            self.history_list.append(row)

    def clear_scores(self) -> None:
        self.scores = clear_scores()
        self.score_label.set_text("—")
        self.verdict_label.set_text("Play a round to see your clarity score")
        self.heard_label.set_text("")
        self.refresh_history()
        self._set_status("History cleared.")

    # ---- Speech ---------------------------------------------------------
    def on_speak(self) -> None:
        if self._recording or self.state_busy:
            return
        if not self.recognizer.available():
            self._set_status(self.recognizer.status())
            return
        self.state_busy = True
        self.speak_button.set_sensitive(False)
        self._set_status("Recording for 5 seconds…")
        GLib.timeout_add(200, self._record_then_transcribe)

    def _record_then_transcribe(self) -> bool:
        try:
            folder = data_dir()
            folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(suffix=".wav", dir=folder, delete=False) as handle:
                wav_path = Path(handle.name)
            self._set_status("Recording… speak clearly now.")
            record_wav(wav_path, seconds=5)
            self._set_status("Loading model / transcribing…")
            heard = self.recognizer.transcribe(wav_path, self._set_status)
            self.finish_round(heard)
            self._set_status("Heard it! Score below.")
        except Exception as error:  # surface problems instead of crashing
            self._set_status(f"Could not transcribe: {error}. Use the demo box below.")
        finally:
            wav_path.unlink(missing_ok=True)
            self.state_busy = False
            self.speak_button.set_sensitive(True)
        return False

    @property
    def state_busy(self) -> bool:
        return getattr(self, "_busy", False)

    @state_busy.setter
    def state_busy(self, value: bool) -> None:
        self._busy = value

    # ---- Demo -----------------------------------------------------------
    def on_demo_score(self) -> None:
        heard = self.demo_entry.get_text().strip()
        if not heard:
            self._set_status("Type what the model heard first.")
            return
        self.finish_round(heard)
        self._set_status("Scored from typed words (demo mode).")

    def on_simulate(self) -> None:
        heard = simulate_listening(self.phrase)
        self.demo_entry.set_text(heard)
        self.finish_round(heard)
        self._set_status("Simulated what a model might hear (demo mode).")


class SpitchApplication(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID)

    def do_activate(self) -> None:
        install_appkit()
        window = self.get_active_window() or SpitchWindow(self)
        window.present()


def main() -> int:
    return SpitchApplication().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
