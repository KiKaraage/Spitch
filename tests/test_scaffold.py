"""Static checks that the running app is the final Home plus the play page."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ScaffoldTests(unittest.TestCase):
    def setUp(self):
        # The app is split into one module per page; these checks look at the
        # source as a whole so a concern can live in any module.
        self.source = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((ROOT / "src").glob("*.py"))
        )

    def test_uses_luma_appwindow(self):
        self.assertIn("from luma_appkit import", self.source)
        self.assertIn("AppWindow", self.source)

    def test_installs_lumaui_once_on_activate(self):
        self.assertIn("install_lumaui()", self.source)
        self.assertIn("def do_activate", self.source)

    def test_has_island_toast_host_and_parts(self):
        for part in ("Island", "ToastHost", "NavigationTrail", "PageHeader", "Place",
                     "TypeLabel", "Card", "ProgressLine", "EmptyState", "bind_navigation_input"):
            self.assertIn(part, self.source)

    def test_no_action_bar(self):
        for gone in ("ActionCenter", "BarModes", "show_bar", "_bar_for", "TabBar"):
            self.assertNotIn(gone, self.source)

    def test_no_prototype_colors(self):
        for gone in ("spitch-home-", "prototype_home.css", "add_style_sheet",
                     "color-mix", "@luma_blue", "@luma_violet", "@luma_amber"):
            self.assertNotIn(gone, self.source)

    def test_home_sections(self):
        for text in ("Let's play today!", "Last round", "Personal best",
                     "Last 5 games", "Level", "Score", "Date & Time", "Settings"):
            self.assertIn(text, self.source)

    def test_home_reads_real_scores(self):
        for part in ("load_scores", "best_score", "add_score", "BANKS", "DAILY_GOAL"):
            self.assertIn(part, self.source)

    def test_settings_is_a_button_not_a_bar_view(self):
        self.assertIn('Button("Settings", variant="plain", icon="settings", on_click=open_settings)', self.source)
        self.assertIn('Place("settings", "Settings")', self.source)
        self.assertNotIn("class RecordsView", self.source)

    def test_big_icons_are_svg(self):
        for part in ("GdkPixbuf.Pixbuf.new_from_file_at_scale",
                     "Gdk.Texture.new_for_pixbuf", "append_texture",
                     "Gtk.Picture.new_for_paintable", 'mic_art(72)'):
            self.assertIn(part, self.source)
        self.assertNotIn('svg_image("mic-vocal", 72)', self.source)

    def test_views_are_plain_pages_not_cards(self):
        self.assertIn("class Page(Gtk.Box)", self.source)
        for cls in ("HomeView", "SettingsView"):
            self.assertIn(f"class {cls}(Page)", self.source)

    def test_home_scroll_content_has_side_and_bottom_inset(self):
        # Luma cards draw their ring/shadow outside the box; the scroll
        # viewport would clip a card that sits flush with its edges. A small
        # top inset keeps the first card off the scroller's top edge.
        for side in ("top", "bottom", "start", "end"):
            self.assertIn(f"content.set_margin_{side}(", self.source)
        self.assertIn("content.set_margin_top(HOME_GAP)", self.source)
        for side in ("bottom", "start", "end"):
            self.assertIn(f"content.set_margin_{side}(PAGE_MARGIN)", self.source)
        self.assertIn("HOME_GAP = INSET[\"card_padding\"] // 2", self.source)
        self.assertIn("self.set_margin_start(0)", self.source)
        self.assertIn("self.set_margin_end(0)", self.source)
        self.assertIn("self.set_margin_bottom(0)", self.source)

    def test_home_header_is_outside_the_scroller_with_a_bottom_margin(self):
        # Title and Settings stay put while the rest of Home scrolls, in a
        # clamp that stops at the same width as the scrolled content.
        self.assertIn("self.append(self.head_clamp)", self.source)
        self.assertIn("self.head_clamp.set_child(head)", self.source)
        self.assertIn("self.head_clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,",
                      self.source)
        self.assertIn("tightening_threshold=HOME_MAX_WIDTH)", self.source)
        self.assertIn("head.set_margin_start(PAGE_MARGIN)", self.source)
        self.assertIn("head.set_margin_end(PAGE_MARGIN)", self.source)
        self.assertIn("head.set_margin_bottom(HOME_GAP)", self.source)
        self.assertNotIn("content.append(head)", self.source)
        home = (ROOT / "src" / "home.py").read_text(encoding="utf-8")
        self.assertNotIn("self.append(head)", home)

    def test_history_columns_share_the_card_width(self):
        self.assertIn("table.set_column_homogeneous(True)", self.source)

    def test_has_no_old_chrome(self):
        # The in-island "Spitch" Toolbar and the bottom StatusBar are gone;
        # the window's own title row stays as LumaUI's identity.
        self.assertNotIn("Toolbar", self.source)
        self.assertNotIn("StatusBar", self.source)

    def test_has_prompt_and_speech_panes(self):
        for text in ("Read this out loud", "Speak", "Result", "Waiting"):
            self.assertIn(text, self.source)

    def test_prompt_block_is_centred_but_text_is_left_aligned(self):
        self.assertIn("self.prompt_clamp = Adw.Clamp(", self.source)
        self.assertIn('MESSAGE_BUBBLE["max_width"]', self.source)
        self.assertIn("self.prompt_clamp.set_child(prompt_box)", self.source)
        self.assertIn("prompt_card = Card(self.prompt_clamp)", self.source)
        self.assertNotIn("self.prompt.label.set_xalign(0.5)", self.source)

    def test_play_back_uses_navigation_trail(self):
        self.assertIn('NavigationTrail(Place("home", "Home"), on_change=self._show_place)', self.source)
        self.assertIn('PageHeader(self.trail)', self.source)
        self.assertIn('Place("play", "Play")', self.source)
        self.assertIn("bind_navigation_input(self, self.trail.back, self.trail.forward)", self.source)
        play = (ROOT / "src" / "play.py").read_text(encoding="utf-8")
        self.assertNotIn("IconOnlyButton(\"chevron-left\"", play)

    def test_speech_pane_is_a_speak_state_plus_a_result_line(self):
        self.assertIn('Button("Speak", variant="key", on_click=self._speak)', self.source)
        self.assertIn('TypeLabel("Waiting", role="title-2")', self.source)
        self.assertIn("def set_result(self, score: int, heard: str, *, save: bool = True)", self.source)

    def test_back_chevron_is_centred_in_its_button(self):
        self.assertIn("def centre_back_glyph(header: PageHeader)", self.source)
        self.assertIn("back_centre.set_center_widget(glyph)", self.source)
        self.assertIn("glyph.unparent()", self.source)

    def test_settings_back_chevron_is_centred_too(self):
        # Both the play page and Settings use the same kit workaround.
        self.assertEqual(self.source.count("centre_back_glyph(self.header)"), 2)
        self.assertIn("self.header = PageHeader(trail)", self.source)

    def test_result_line_has_bottom_inset(self):
        self.assertIn("result_box.set_margin_bottom(8)", self.source)

    def test_result_line_is_centre_aligned(self):
        self.assertIn("label.set_halign(Gtk.Align.CENTER)", self.source)
        self.assertIn("label.label.set_xalign(0.5)", self.source)
        self.assertIn("label.label.set_justify(Gtk.Justification.CENTER)", self.source)
        self.assertIn("for label in (result_title, self.result):", self.source)

    def test_speak_button_uses_separate_speech_and_inference_modules(self):
        self.assertIn("from speech import capture_round", self.source)
        self.assertIn("from inference import Recognizer", self.source)
        self.assertIn("from scoring import score_phrase", self.source)
        self.assertIn("def capture_round(", self.source)
        self.assertIn("def clarity(", self.source)
        self.assertIn("record_wav(wav, seconds=seconds)", self.source)
        self.assertIn("clarity(target, heard)", self.source)
        self.assertIn('add_score(score, self.prompt.get_text(), heard, "basic", self.model_label,', self.source)
        self.assertIn("recognizer=self.recognizer", self.source)
        self.assertIn("language=phrase.language, level=phrase.level, round_id=self.game.round_id", self.source)

    def test_panes_stack_then_split_at_width(self):
        self.assertIn("class PlayView(Gtk.Box)", self.source)
        self.assertIn("orientation=Gtk.Orientation.VERTICAL, spacing=0", self.source)
        self.assertIn("min-width: 600sp", self.source)
        self.assertIn("Gtk.Orientation.HORIZONTAL", self.source)

    def test_panes_are_equal_halves_on_a_fold_and_short_on_a_phone(self):
        # A phone gives the round pane more height so every state fits without
        # scrolling; a fold or desktop still splits the panes into equal halves.
        self.assertIn("def _pane_shape", self.source)
        self.assertIn("self.panes.set_homogeneous(horizontal)", self.source)
        self.assertIn("self.prompt_card.set_size_request(-1, -1 if horizontal else 220)",
                      self.source)
        self.assertIn('self.panes.connect("notify::orientation", self._pane_shape)',
                      self.source)

    def test_panes_use_luma_metrics_not_hand_set_margins(self):
        self.assertIn("from luma_appkit.lumaui_tokens import GUTTER, INSET, MESSAGE_BUBBLE", self.source)
        self.assertIn('PAGE_INSET = INSET["card_padding"]', self.source)
        self.assertIn('PANE_GUTTER = GUTTER["phone"]', self.source)
        # The inset lives inside the scroller, so cards aren't flush with its
        # clipping edges; the page only insets the header's top and sides.
        self.assertIn("self.panes.set_margin_top(PAGE_INSET + 4)", self.source)
        self.assertIn("self.panes.set_margin_bottom(12)", self.source)
        self.assertIn("self.panes.set_margin_start(PAGE_INSET)", self.source)
        self.assertIn("self.panes.set_margin_end(PAGE_INSET)", self.source)
        self.assertIn("self.set_margin_top(PAGE_INSET)", self.source)
        self.assertIn("self.header.set_margin_start(PAGE_INSET)", self.source)
        self.assertIn("self.header.set_margin_end(PAGE_INSET)", self.source)
        self.assertNotIn("self.play.set_margin_start", self.source)
        self.assertNotIn("self.play.set_margin_end", self.source)
        self.assertNotIn("self.play.set_margin_bottom", self.source)

    def test_has_commands_and_shortcut(self):
        self.assertIn("CommandRegistry", self.source)
        self.assertIn("shortcut=", self.source)

    def test_start_button_uses_the_start_command(self):
        self.assertIn('Button("Start game"', self.source)
        self.assertIn('"spitch.start"', self.source)

    def test_contract_points_at_the_scaffold(self):
        contract = (ROOT / "luma-app.toml").read_text(encoding="utf-8")
        self.assertIn('entrypoint = "src/main.py"', contract)

    def test_round_drives_a_one_of_five_tally(self):
        for part in ("from round import RoundEngine", 'self.game = self._new_round()',
                     'self.tally = TypeLabel("1 of 5", role="title-2")',
                     'f"{self.game.position} of {self.game.size}"',
                     "self.game.record(heard, score)", "self._render_sentence()"):
            self.assertIn(part, self.source)

    def test_each_sentence_shows_heard_text_and_a_coaching_line(self):
        for part in ("from scoring import marked_heard", "from scoring import score_phrase",
                     "from scoring import marked_heard, simulate_listening, verdict",
                     "marked_heard(challenge_target(phrase, self.choice), heard)", "Pango.attr_underline_new",
                     "verdict(score)", 'self.feedback_score.set_text(f"{score} / 100")',
                     'Button("Next sentence", variant="key", on_click=self._next)'):
            self.assertIn(part, self.source)

    def test_feedback_is_a_centred_column_over_a_fading_tone_wash(self):
        play = (ROOT / "src" / "play.py").read_text(encoding="utf-8")
        ui = (ROOT / "src" / "ui.py").read_text(encoding="utf-8")
        for part in ("PLAYER_MAX_WIDTH = 420", "FEEDBACK_MAX_WIDTH = 420",
                     "self.player_clamp = Adw.Clamp(",
                     'self.feedback_score = centred_type("", "hero")',
                     'Button("Retry", variant="fill", on_click=self._retry)',
                     "self.retry_button.set_visible(offer)",
                     "feedback_slot.add_overlay(feedback_column)"):
            self.assertIn(part, play)
        for part in ("class ScoreWash(Gtk.Widget)", "luma_green", "luma_amber",
                     "luma_destructive", "add_tick_callback"):
            self.assertIn(part, ui)

    def test_a_retry_is_handled_before_the_current_phrase_is_read(self):
        # On sentence 5 the round is already complete, so current_phrase is
        # None until retry() reopens it. Reading it first silently drops the
        # retry and leaves the player stuck on Speak with no feedback.
        play = (ROOT / "src" / "play.py").read_text(encoding="utf-8")
        body = play.split("    def set_result(", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("retrying = self._retrying", body)
        self.assertLess(body.index("retrying = self._retrying"),
                        body.index("phrase = self.game.current_phrase"))
        self.assertIn("    def open_for_retry(self)",
                      (ROOT / "src" / "round.py").read_text(encoding="utf-8"))
        self.assertIn("self.game.open_for_retry()",
                      play.split("    def _retry(", 1)[1].split("\n    def ", 1)[0])

    def test_speech_has_a_visible_countdown_and_no_pause(self):
        # The no-pause rule is about a speech turn, not about model downloads:
        # Settings has a Pause control for a running download, so scope this
        # check to the pages that own the speech timer.
        speech = "\n".join(
            (ROOT / "src" / name).read_text(encoding="utf-8")
            for name in ("play.py", "speech.py")
        )
        for part in ("ProgressLine(1.0, size=\"hero\", label=\"Speech time left\")",
                     'self.countdown = TypeLabel("60s", role="numeric")',
                     "GLib.timeout_add_seconds(1, self._tick)",
                     "self.progress.set_fraction", "self._capture_failed(\"Time is up\")"):
            self.assertIn(part, self.source)
        for gone in ("Pause", "pause", "resume"):
            self.assertNotIn(gone, speech)

    def test_round_summary_returns_home_automatically(self):
        for part in ('TypeLabel("Round complete", role="title-1")',
                     "self.game.summary()", "self._home_timer_id = GLib.timeout_add_seconds(4,",
                     "self.trail.back()", 'Button("Back to Home", variant="fill", on_click=self._home)'):
            self.assertIn(part, self.source)

    def test_back_leaves_early_and_round_state_survives_a_width_change(self):
        for part in ("def suspend(self)", "self.play.suspend()", "self.play.start_round(choice)",
                     "self.states = Gtk.Stack()", "self.states.set_visible_child_name"):
            self.assertIn(part, self.source)
        self.assertIn('if place.view != "play":', self.source)

    def test_demo_path_is_labelled_honestly(self):
        self.assertIn('Button("Simulate (no mic)", variant="plain", on_click=self._simulate)',
                      self.source)
        self.assertIn('"Heard (demo)" if self._demo else "Heard"', self.source)
        self.assertIn("simulate_listening(target, 0.4)", self.source)

    def test_records_is_a_trail_step_from_home(self):
        for part in ("from records import AttemptsView", "class AttemptsView(Page)",
                     'Button("See all attempts", variant="plain", icon="history", on_click=open_records)',
                     'Place("records", "Records")', "self.records.refresh()",
                     'primary=("Start game", self.start)'):
            self.assertIn(part, self.source)

    def test_records_lists_every_attempt_with_its_details(self):
        for part in ("from storage import best_by_level, load_scores", 'Inset(padding="list")',
                     "for item in reversed(scores)", "item.get('model', '')",
                     "Heard: ", "self.content.append(rows)", "Best by level"):
            self.assertIn(part, self.source)

    def test_home_shows_bests_streak_and_trend(self):
        for part in ("from storage import best_score, load_scores, streak_days, weekly_average",
                     "CountBadge(0)", 'StatusPill("not-on-luma", "Start a streak")',
                     "self.attempt_count.set_count(len(scores))",
                     '_stat_card("Day streak", str(streak))',
                     '_stat_card("7-day avg", str(weekly_average(scores)))'):
            self.assertIn(part, self.source)

    def test_chooser_lists_bundled_challengers_with_details(self):
        # The chooser is step 1, shared by onboarding and Settings. A row is a
        # name, one compact sublabel and one sentence; no detail card.
        # Timestamp lives in sublabel after size with interpunct, info button is
        # a separate column outside the selector.
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        self.assertIn('TypeLabel("Choose your challenger", role="title-1")', chooser)
        self.assertIn('Inset(padding="list")', chooser)
        for part in ("item.description", "sublabel(item)", "is_installed(",
                     '"Downloaded"', "self.footer = footer",
                     "_info_buttons", "_open_lang_popover_for",
                     "lumaui-choice-row", "lumaui-panel-row"):
            self.assertIn(part, chooser)
        for gone in ("item.hint", "detail_title", "detail_body", "Not downloaded",
                     "f\"{item.description} — {item.release}\""):
            self.assertNotIn(gone, chooser)
        self.assertIn("self.chooser_button = Button(", settings)
        self.assertIn('"Choose your challenger", variant="fill"', settings)
        catalogue = (ROOT / "src" / "models.py").read_text(encoding="utf-8")
        for repo in ("csukuangfj/sherpa-onnx-whisper-tiny",
                     "csukuangfj/sherpa-onnx-whisper-base",
                     "csukuangfj/sherpa-onnx-whisper-small",
                     "csukuangfj/sherpa-onnx-whisper-distil-small.en",
                     "csukuangfj/sherpa-onnx-whisper-distil-medium.en",
                     "csukuangfj/sherpa-onnx-moonshine-tiny-en-int8",
                     "csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"):
            self.assertIn(repo, catalogue)
        for part in ("ROLE_ORDER =", '"moonshine":', '"parakeet_tdt":'):
            self.assertIn(part, catalogue)

    def test_chooser_brings_your_own_with_visible_progress(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        flow = chooser + (ROOT / "src" / "downloads.py").read_text(encoding="utf-8")
        self.assertIn('TypeLabel("Bring your own challenger", role="title-2")', chooser)
        for part in ("TextField(", "parse_repo(", "fetch_repo_files(", "download_files(",
                     "sherpa_files(", "GLib.idle_add(self._show_progress",
                     'ProgressLine(0.0, size="hero", label="Challenger download")',
                     "Download selected files", "ListEmptyState(", 'find_state = "empty"'):
            self.assertIn(part, flow)

    def test_settings_content_is_capped_to_luma_ui_measure(self):
        ui = (ROOT / "src" / "ui.py").read_text(encoding="utf-8")
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        self.assertIn("CONTENT_MAX_WIDTH = 720", ui)
        for part in ("CONTENT_MAX_WIDTH", "self.clamp = Adw.Clamp(",
                     "tightening_threshold=CONTENT_MAX_WIDTH",
                     "self.clamp.set_child(self.content)",
                     "scroll.set_child(self.clamp)"):
            self.assertIn(part, settings)

    def test_chooser_download_is_explicit_and_manageable(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in ("from downloads import DownloadManager", "self.manager = _MANAGER",
                     "self.manager.start(", "Download & use", "Cancel",
                     "DestructiveDialog.ask(", "Stop this download?",
                     "show_success(", "show_error(", "_retry", "GLib.idle_add(self._download_state"):
            self.assertIn(part, chooser)
        for gone in ("Delete files", "red destructive", "_toggle_pause"):
            self.assertNotIn(gone, chooser)

    def test_choosing_a_challenger_does_not_start_a_download(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        choose = chooser.split("    def _select(", 1)[1].split("\n    def ", 1)[0]
        self.assertNotIn("save_preferences", choose)
        self.assertNotIn("self.manager.start", choose)
        self.assertNotIn("self._start_download", choose)
        for gone in ("Selecting never downloads", "Choosing never downloads"):
            self.assertNotIn(gone, chooser)

    def test_settings_opens_the_chooser_from_a_button(self):
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        for part in ("from challenger import CUSTOM, ChallengerFlow",
                     "self.chooser_button = Button(",
                     '"Choose your challenger", variant="fill"',
                     "self.flow = ChallengerFlow(",
                     "on_discard=self._refresh_chooser",
                     "on_installed=self._refresh_chooser",
                     "on_continue=self._close_flow",
                     "def _refresh_chooser(", "self.prefs = load_preferences()",
                     "self.flow.present(self.chooser_button)",
                     "def _close_flow("):
            self.assertIn(part, settings)
        self.assertNotIn("self.manager = DownloadManager()", settings)
        self.assertNotIn("def _download(", settings)
        self.assertNotIn("self.pages = Gtk.Stack()", settings)
        self.assertNotIn('self.pages.set_visible_child_name("challenger")', settings)

    def test_chooser_is_a_modal_with_a_push_pop_stack(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        for part in ("class ChallengerFlow(Gtk.Box)",
                     "self.scroller = Gtk.ScrolledWindow(",
                     "self.append(self.scroller)",
                     "self.footer = footer",
                     "Card(self, padded=True)",
                     'self.card.add_css_class("lumaui-dialog")',
                     "LayerHost.window_host(where)",
                     "host.present_modal(",
                     "on_cancel=self._discard",
                     "def set_body(", "def push(", "def pop(",
                     "def replace_top(", "def should_pop(",
                     "self.back = IconOnlyButton(back_glyph",
                     "self.title.set_text(title)",
                     "root.add_controller(self._keys)",
                     "Gtk.PropagationPhase.CAPTURE",
                     "self._pop()"):
            self.assertIn(part, chooser)
        self.assertIn("from luma_appkit import", chooser)
        # The onboarding page opens the modal; it hosts no inline chooser.
        for part in ("hero_art()", "self.flow = ChallengerFlow(",
                     "self.flow.present(self)", 'Button("Finish setup"'):
            self.assertIn(part, onboarding)
        for gone in ("self.step1_mark", "self.step2_mark", "click_outside",
                     "_fit_flow", "self.states.add_named(self.flow"):
            self.assertNotIn(gone, onboarding)

    def test_settings_has_no_language_checkboxes(self):
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        for gone in ("_build_languages", "available_languages()", "Checkbox(", "Keep at least one language"):
            self.assertNotIn(gone, settings)
        gate = (ROOT / "src" / "start_gate.py").read_text(encoding="utf-8")
        for part in ("language_a", "language_b", "Language A", "Language B"):
            self.assertIn(part, gate)

    def test_settings_has_no_length_controls(self):
        for gone in ("Recording length", "Sentence length", "recording_length",
                     "sentence_length", "length_setting"):
            self.assertNotIn(gone, self.source)

    def test_captured_clip_can_be_replayed_from_feedback(self):
        for part in ("VoiceClip(", "on_toggle=self._toggle_clip", "play_clip(", "stop_clip()",
                     "clip_duration(", "clip_path().is_file()", "def _clip_ended("):
            self.assertIn(part, self.source)

    def test_round_toasts_use_a_plain_past_tense_voice(self):
        self.assertIn('"Round scored · New best" if summary["best"] > self._previous_best '
                      'else "Round scored"', self.source)
        self.assertIn('Toast.show(self.host, message, kind="saved")', self.source)

    def test_empty_states_offer_a_primary_action(self):
        self.assertGreaterEqual(self.source.count('primary=("Start game", self.start)'), 2)

    def test_home_scroll_width_is_capped_on_every_screen(self):
        # A phone is narrower than the maximum, so the cap only bites once the
        # window is wide. Keeping it off the breakpoint makes it reliable in a
        # headless probe too.
        for part in ("HOME_MAX_WIDTH = 720",
                     "self.clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,",
                     "scroll.set_child(self.clamp)"):
            self.assertIn(part, self.source)
        self.assertNotIn('wide.add_setter(self.home.clamp, "maximum-size", HOME_MAX_WIDTH)',
                         self.source)

    def test_records_history_is_capped_like_settings(self):
        for part in ("self.clamp = Adw.Clamp(maximum_size=CONTENT_MAX_WIDTH,",
                     "scroll.set_child(self.clamp)"):
            self.assertIn(part, self.source)

    def test_near_silent_recordings_are_refused_before_scoring(self):
        for part in ("SILENCE_RMS = 0.01", "class SilentRecording(Exception)",
                     "audio_level(samples) < SILENCE_RMS",
                     "move closer and speak a little louder"):
            self.assertIn(part, self.source)

    def test_settings_back_goes_through_the_trail(self):
        self.assertIn("SettingsView(self.trail, self.host)",
                      self.source)
        self.assertIn('Place("settings", "Settings")', self.source)

    def test_first_run_shows_onboarding_and_a_returning_run_shows_home(self):
        main = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
        for part in (
            "from onboarding import OnboardingView",
            "from preferences import load_preferences",
            'self.onboarding = OnboardingView(self.host, self._finish_onboarding)',
            'self.stack.add_named(self.onboarding, "onboarding")',
            "first_run = not load_preferences().onboarding_done",
            "self.stack.set_visible_child(self.onboarding if first_run else self.home)",
            "def _finish_onboarding(self)",
            "self.stack.set_visible_child(self.home)",
        ):
            self.assertIn(part, main)
        # Setup is shown on the stack, never pushed as a trail place: Back
        # cannot navigate to it and a completed run starts at Home.
        self.assertNotIn('Place("onboarding"', main)

    def test_onboarding_is_one_centred_column_and_discard_never_completes(self):
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in (
            "class OnboardingView(Page)",
            "from challenger import CUSTOM, ChallengerFlow",
            "self.flow = ChallengerFlow(",
            "on_discard=self._show_welcome",
            "on_continue=self._show_ready",
            "self.flow.present(self)",
            "hero_art()",
            "Adw.Clamp(maximum_size=520, tightening_threshold=520",
            "halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER",
            "label.label.set_xalign(0.5)",
            "label.label.set_justify(Gtk.Justification.CENTER)",
            'self._centred("Welcome to Spitch", "title-1")',
            "def _refresh_state(self)",
            "self.start_button.set_sensitive(installed)",
            "is_installed(",
            "def _start(self, _button=None)",
            "prefs.onboarding_done = True",
            "save_preferences(prefs)",
            "self.on_start()",
        ):
            self.assertIn(part, onboarding)
        for gone in ("self.step1_mark", "self.step2_mark", "skip_button",
                     "Go to Ready to play", "Read five sentences out loud",
                     "indicator", "def _step(", "def _fit_flow("):
            self.assertNotIn(gone, onboarding)
        # Dismissing the card at its root saves nothing and starts no job.
        discard = chooser.split("    def _discard(self)", 1)[1].split("\n    def ", 1)[0]
        for gone in ("save_preferences", "manager.start", "_start_download",
                     "onboarding_done"):
            self.assertNotIn(gone, discard)
        welcome = onboarding.split("    def _show_welcome(", 1)[1].split("\n    def ", 1)[0]
        for gone in ("save_preferences", "on_start", "onboarding_done"):
            self.assertNotIn(gone, welcome)

    def test_finish_setup_has_a_check_icon_and_completion_is_in_the_dialog(self):
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        self.assertIn('Button("Finish setup", variant="key", icon="check",',
                      onboarding)
        self.assertIn('completion_copy="Setup is complete. Finish setup to go to Home."',
                      onboarding)
        self.assertNotIn("Setup is complete. Your challenger", onboarding)
        self.assertNotIn("Read five sentences out loud", onboarding)
        self.assertIn("show_success(confirmation, self.completion_copy)", chooser)

    def test_chooser_footer_says_download_or_continue(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in ('"Continue" if installed else "Download"',
                     "def _sync_footer(", "def _primary_action(",
                     "self.primary.set_label(",
                     "CHOOSER_WIDTH = 560", "SCROLL_CAP = 420",
                     'Inset(padding="list")',
                     "lumaui-panel-row"):
            self.assertIn(part, chooser)
        # The action is in the footer, never repeated inside a model card.
        self.assertNotIn("def _row_action(", chooser)
        self.assertNotIn("self.actions[item.id]", chooser)

    def test_chooser_header_has_the_subtitle_and_footer_the_custom_link(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        for part in ("self.subtitle = TypeLabel(", "titles.append(self.subtitle)",
                     "self.subtitle.set_text(note)",
                     "footer.append(self.custom_link)",
                     "self.footer_spacer = Gtk.Box(hexpand=True)",
                     "self.actions = actions",
                     "self.footer.set_orientation(Gtk.Orientation.VERTICAL)",
                     "self.states.set_margin_start(4)",
                     "self.states.set_margin_end(4)"):
            self.assertIn(part, chooser)
        self.assertNotIn("self.set_margin_start(12)", chooser)
        choose = chooser.split("    def _build_choose(", 1)[1].split("\n    def ", 1)[0]
        self.assertNotIn("custom_link", choose)
        self.assertNotIn("Pick a challenger to install", choose)

    def test_continue_closes_the_card_before_handing_over(self):
        chooser = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        body = chooser.split("    def _continue(", 1)[1].split("\n    def ", 1)[0]
        for part in ("handle, self._handle = self._handle, None",
                     "self._detach_keys()", "handle.close()",
                     "self.on_continue()"):
            self.assertIn(part, body)

    def test_welcome_button_wraps_its_text(self):
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        self.assertIn("choose.set_halign(Gtk.Align.CENTER)", onboarding)
        self.assertNotIn("choose.set_hexpand(True)", onboarding)

    def test_esc_depth_rule_pops_only_above_the_root(self):
        # challenger.py needs luma_appkit, which plain Python cannot import, so
        # exercise the pure helper straight out of the module's syntax tree.
        import ast

        source = (ROOT / "src" / "challenger.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        node = next(item for item in tree.body
                    if isinstance(item, ast.FunctionDef) and
                    item.name == "should_pop")
        namespace: dict = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]),
                     "<should_pop>", "exec"), namespace)
        should_pop = namespace["should_pop"]
        for depth in (0, 1):
            self.assertFalse(should_pop(depth))
        for depth in (2, 3):
            self.assertTrue(should_pop(depth))
        # The root controller consumes Esc only when there is a page to pop.
        key = source.split("    def _root_key(", 1)[1].split("\n    def ", 1)[0]
        for part in ("if not should_pop(self.depth):", "return False",
                     "self._pop()", "return True"):
            self.assertIn(part, key)

    def test_settings_replays_setup_with_explicit_wording(self):
        settings = (ROOT / "src" / "settings.py").read_text(encoding="utf-8")
        main = (ROOT / "src" / "main.py").read_text(encoding="utf-8")
        # Replay setup lives in the app menu, not in Settings.
        self.assertNotIn('Replay setup', settings)
        self.assertNotIn('def _replay', settings)
        for part in (
            '"Replay setup"',
            'icon="rotate-ccw"',
            'icon="play"',
            'icon="log-out"',
            'Command("spitch.replay"',
            'Command("app.about"',
            'Command("application.quit"',
            "SettingsView(self.trail, self.host)",
            "def _replay_onboarding(self)",
            'self.stack.set_visible_child(self.onboarding)',
        ):
            self.assertIn(part, main)
        # Menu items all carry icons
        for part in (
            'Command("spitch.start", "Start game"',
            'icon="play"',
            'Command("spitch.replay", "Replay setup"',
            'icon="rotate-ccw"',
            'Command("app.about"',
            'icon="info"',
            'icon="log-out"',
        ):
            self.assertIn(part, main)


    def test_start_gate_has_modes_and_wrapped_slide_switchers(self):
        gate = (ROOT / "src" / "start_gate.py").read_text(encoding="utf-8")
        onboarding = (ROOT / "src" / "onboarding.py").read_text(encoding="utf-8")
        for part in (
            'TypeLabel("Choose your challenge", role="title-1")',
            "ModeSwitch(", "fill=True, on_change=self._mode_changed",
            "SLIDE_LEFT", "SLIDE_RIGHT", "reduced_motion()",
            "def _step(self, field: str, direction: int)",
            "on_cancel=self._on_cancel", "save_preferences(prefs)",
        ):
            self.assertIn(part, gate)
        self.assertIn("Every time you press Start you will choose your challenge", onboarding)


    def test_gate_shows_download_and_inset_wells(self):
        gate = (ROOT / "src" / "start_gate.py").read_text(encoding="utf-8")
        for part in ('self.primary = Button("Start"', 'set_label_text("Start" if installed else "Download")',
                     "Inset(padding=\"none\"", "raised=True", "def set_bounds(self, count: int)",
                     "self.previous.set_sensitive(enabled)"):
            self.assertIn(part, gate)


    def test_gate_returns_after_download(self):
        gate = (ROOT / "src" / "start_gate.py").read_text(encoding="utf-8")
        for part in ("on_discard=self._return_from_download", "on_continue=self._return_from_download",
                     "def _return_from_download(self)", "def _reopen_after_download(self)"):
            self.assertIn(part, gate)


if __name__ == "__main__":
    unittest.main()
