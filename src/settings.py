#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Settings: choose a challenger, bring one of your own, and pick languages.

The bundled challengers are a single-choice list; languages are several
Checkbox rows inside a Luma `Inset(padding="list")`, because LumaUI 0.1 has no
multiselect part. Downloads run off the main loop and report progress in place.
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Checkbox,
    ChoiceList,
    Inset,
    PageHeader,
    ProgressLine,
    TextField,
    Toast,
    TypeLabel,
)

from models import (  # noqa: E402
    CURATED,
    RepoFile,
    challenger_by_id,
    download_files,
    fetch_repo_files,
    files_for,
    is_installed,
    parse_repo,
    repo_dir,
    sherpa_files,
    size_label,
)
from preferences import load_preferences, save_preferences  # noqa: E402
from sentences import available_languages, language_name  # noqa: E402
from ui import PAGE_MARGIN, Page, centre_back_glyph  # noqa: E402

CUSTOM = "custom"


class SettingsView(Page):
    """A trail page pushed from Home, with no action bar of its own."""

    def __init__(self, trail, host) -> None:
        super().__init__()
        self.trail = trail
        self.host = host
        self.prefs = load_preferences()
        self.header = PageHeader(trail)
        centre_back_glyph(self.header)
        self.append(self.header)

        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for side in ("top", "bottom", "start", "end"):
            getattr(self.content, f"set_margin_{side}")(PAGE_MARGIN)
        scroll.set_child(self.content)
        self.append(scroll)

        self.byo_files: tuple[RepoFile, ...] = ()
        self.byo_checks: dict[str, Checkbox] = {}
        self.byo_selected: tuple[str, ...] = ()
        self._busy = False
        self._build_challengers()
        self._build_custom()
        self._build_languages()

    # ---- Bundled challengers --------------------------------------------

    def _build_challengers(self) -> None:
        self.content.append(TypeLabel("Choose your challenger", role="title-1"))
        self.choice_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.content.append(self.choice_slot)
        self._render_choices()

        self.detail = Inset(padding="card")
        self.detail_title = TypeLabel("", role="title-2")
        self.detail_body = TypeLabel("", role="body", wrap=True)
        self.detail_body.set_hexpand(True)
        self.detail_state = TypeLabel("", role="caption", wrap=True)
        for label in (self.detail_title, self.detail_body, self.detail_state):
            self.detail.append(label)
        self.content.append(self.detail)
        self._render_detail()

        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.progress_box.set_visible(False)
        self.progress = ProgressLine(0.0, size="hero", label="Challenger download")
        self.progress_caption = TypeLabel("", role="caption", wrap=True)
        self.progress_box.append(self.progress)
        self.progress_box.append(self.progress_caption)
        self.content.append(self.progress_box)

    def _render_choices(self) -> None:
        choices = []
        for item in CURATED:
            state = "Ready" if is_installed(item.repo, files_for(item)) else "Not downloaded"
            detail = " · ".join((item.description, item.hint, state))
            choices.append((item.id, item.name, detail))
        if self.prefs.challenger == CUSTOM:
            state = ("Ready" if self.prefs.byo_repo and is_installed(
                self.prefs.byo_repo, self.prefs.byo_files) else "Not downloaded")
            choices.append((CUSTOM, "Custom challenger",
                            f"{self.prefs.byo_repo or 'Bring your own'} · {state}"))
        selected = self.prefs.challenger if any(key == self.prefs.challenger
                                                 for key, _, _ in choices) else CURATED[0].id
        old = self.choice_slot.get_first_child()
        if old is not None:
            old.unparent()
        listing = ChoiceList(choices, selected=selected, on_choose=self._choose)
        listing.set_hexpand(True)
        self.choice_slot.append(listing)

    def _render_detail(self) -> None:
        chosen = challenger_by_id(self.prefs.challenger)
        if chosen is not None:
            files = files_for(chosen)
            ready = is_installed(chosen.repo, files)
            self.detail_title.set_text(chosen.name)
            self.detail_body.set_text(
                f"{chosen.description} {chosen.hint}. {chosen.languages}. {size_label(chosen.size_mb)}."
            )
            self.detail_state.set_text(
                "Ready on this device — selecting it needs no download."
                if ready else "Not downloaded yet — select it to download."
            )
            return
        repo = self.prefs.byo_repo or "No custom challenger yet"
        files = self.prefs.byo_files
        ready = bool(repo and files and is_installed(repo, files))
        self.detail_title.set_text("Custom challenger")
        self.detail_body.set_text(f"{repo} · {len(files)} files · sherpa-onnx ONNX model.")
        self.detail_state.set_text(
            "Ready on this device." if ready else
            "Find files, choose the three model files, then download them below."
        )

    def _choose(self, key: str) -> None:
        if self._busy:
            return
        previous = self.prefs.challenger
        self.prefs.challenger = key
        save_preferences(self.prefs)
        self._render_choices()
        self._render_detail()
        if key == CUSTOM:
            Toast.show(self.host, "Custom challenger selected", kind="place")
            return
        chosen = challenger_by_id(key)
        if chosen is None:
            return
        files = files_for(chosen)
        if is_installed(chosen.repo, files):
            Toast.show(self.host, f"{chosen.name} selected", kind="place")
            return
        self._download(
            chosen.repo, files, chosen.name, self._after_curated,
            rollback=lambda: self._restore(previous),
        )

    def _restore(self, challenger: str) -> None:
        """Undo a selection whose download did not finish."""
        self.prefs.challenger = challenger
        save_preferences(self.prefs)
        self._render_choices()
        self._render_detail()

    def _after_curated(self) -> None:
        self._render_choices()
        self._render_detail()

    # ---- Bring your own challenger --------------------------------------

    def _build_custom(self) -> None:
        self.content.append(TypeLabel("Bring your own challenger", role="title-1"))
        self.content.append(TypeLabel(
            "Enter a public Hugging Face model id, then choose its sherpa-onnx "
            "ONNX and token files.", role="body", wrap=True,
        ))
        self.repo_input = TextField(
            "Hugging Face model", placeholder="publisher/model",
            hint="Public models only — no token is needed.",
            on_activate=lambda _text: self._lookup_files(),
        )
        self.content.append(self.repo_input)
        find_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        find_row.append(Button("Find files", variant="fill", on_click=self._lookup_files))
        self.content.append(find_row)

        self.byo_status = TypeLabel("", role="caption", wrap=True)
        self.content.append(self.byo_status)
        self.byo_box = Inset(padding="list")
        self.content.append(self.byo_box)
        self.download_button = Button(
            "Download selected files", variant="key", on_click=self._download_byo,
            sensitive=False,
        )
        self.content.append(self.download_button)

    @staticmethod
    def _mb_label(size: int) -> str:
        return f"{size / 1_000_000:.1f} MB"

    @staticmethod
    def _clear(widget: Gtk.Widget) -> None:
        child = widget.get_first_child()
        while child is not None:
            child.unparent()
            child = widget.get_first_child()

    def _lookup_files(self) -> None:
        if self._busy:
            return
        try:
            repo = parse_repo(self.repo_input.text)
        except ValueError as exc:
            Toast.show(self.host, str(exc), kind="error")
            return
        self.byo_status.set_text(f"Looking up files in {repo}…")
        self.repo_input.text = repo

        def work() -> None:
            try:
                files = fetch_repo_files(repo)
            except ValueError as exc:
                GLib.idle_add(self._lookup_done, repo, (), str(exc))
            else:
                GLib.idle_add(self._lookup_done, repo, files, "")

        threading.Thread(target=work, daemon=True).start()

    def _lookup_done(self, repo: str, files: tuple[RepoFile, ...], error: str) -> None:
        self._clear(self.byo_box)
        self.byo_checks.clear()
        self.byo_files = files
        self.byo_selected = ()
        self.download_button.set_sensitive(False)
        if error:
            self.byo_status.set_text(f"Could not list {repo}: {error}")
            Toast.show(self.host, "Could not find that model", kind="error")
            return
        for item in files:
            row, mark = self._check_row(
                item.name, False,
                lambda _checked, name=item.name: self._byo_toggle(name),
                note=self._mb_label(item.size) if item.size else None,
            )
            self.byo_checks[item.name] = mark
            self.byo_box.append(row)
        self.byo_status.set_text(
            f"Choose one encoder .onnx, one decoder .onnx and one tokens .txt from {repo}."
        )

    def _byo_toggle(self, _name: str) -> None:
        selected = tuple(name for name, mark in self.byo_checks.items() if mark.checked)
        try:
            sherpa_files(selected)
        except ValueError as exc:
            self.byo_selected = ()
            self.byo_status.set_text(str(exc))
            self.download_button.set_sensitive(False)
            return
        self.byo_selected = selected
        total = sum(item.size for item in self.byo_files if item.name in selected)
        self.byo_status.set_text(
            f"sherpa-onnx files ready · {self._mb_label(total) if total else 'files selected'}."
        )
        self.download_button.set_sensitive(True)

    def _download_byo(self) -> None:
        if self._busy:
            return
        try:
            repo = parse_repo(self.repo_input.text)
            encoder, decoder, tokens = sherpa_files(self.byo_selected)
        except ValueError as exc:
            Toast.show(self.host, str(exc), kind="error")
            return
        files = (encoder, decoder, tokens)
        previous = (self.prefs.challenger, self.prefs.byo_repo, self.prefs.byo_files)
        self.prefs.challenger = CUSTOM
        self.prefs.byo_repo = repo
        self.prefs.byo_files = files
        save_preferences(self.prefs)
        self._render_choices()
        self._render_detail()
        def rollback() -> None:
            (self.prefs.challenger, self.prefs.byo_repo,
             self.prefs.byo_files) = previous
            save_preferences(self.prefs)
            self._render_choices()
            self._render_detail()

        self._download(repo, files, repo, self._after_custom, rollback=rollback)

    def _after_custom(self) -> None:
        self._render_choices()
        self._render_detail()

    # ---- Shared download flow -------------------------------------------

    def _download(self, repo: str, files, label: str, finish, rollback=None) -> None:
        self._busy = True
        self.choice_slot.set_sensitive(False)
        self.download_button.set_sensitive(False)
        self.progress_box.set_visible(True)
        self.progress.set_fraction(0.0)
        self.progress_caption.set_text(f"Downloading {label}…")

        def work() -> None:
            try:
                download_files(repo, files, repo_dir(repo), on_progress=self._progress)
            except Exception as exc:  # network, disk or a bad file list
                GLib.idle_add(self._download_done, False, label, str(exc), finish, rollback)
            else:
                GLib.idle_add(self._download_done, True, label, "", finish, rollback)

        threading.Thread(target=work, daemon=True).start()

    def _progress(self, fraction: float, name: str) -> None:
        GLib.idle_add(self._show_progress, fraction, name)

    def _show_progress(self, fraction: float, name: str) -> bool:
        self.progress.set_fraction(fraction)
        self.progress_caption.set_text(f"Downloading {name}…")
        return False

    def _download_done(self, ok: bool, label: str, error: str, finish, rollback=None) -> bool:
        self._busy = False
        if not ok and rollback is not None:
            rollback()
        self.choice_slot.set_sensitive(True)
        self.progress.set_fraction(1.0 if ok else 0.0)
        self.progress_caption.set_text(
            f"{label} downloaded" if ok else f"Download failed: {error}"
        )
        Toast.show(self.host, f"{label} downloaded" if ok else "Download failed",
                   kind="downloaded" if ok else "error")
        finish()
        return False

    # ---- Languages -------------------------------------------------------

    def _build_languages(self) -> None:
        self.content.append(TypeLabel("Languages", role="title-1"))
        self.content.append(TypeLabel(
            "Rounds draw sentences from every language you select.", role="body", wrap=True,
        ))
        self.lang_box = Inset(padding="list")
        self.lang_checks: dict[str, Checkbox] = {}
        for code in available_languages():
            row, mark = self._check_row(
                language_name(code), code in self.prefs.languages,
                lambda checked, chosen=code: self._toggle_language(chosen, checked),
            )
            self.lang_checks[code] = mark
            self.lang_box.append(row)
        self.content.append(self.lang_box)

    @staticmethod
    def _check_row(label: str, checked: bool, on_toggle, note: str | None = None):
        """A Luma checkbox mark in a tappable row, for several-at-once choices."""
        mark = Checkbox(checked=checked)
        button = Gtk.Button(accessible_role=Gtk.AccessibleRole.CHECKBOX)
        button.add_css_class("lumaui-panel-row")
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        line.append(mark)
        words = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        words.append(TypeLabel(label, role="body", wrap=True))
        if note:
            words.append(TypeLabel(note, role="caption"))
        line.append(words)
        button.set_child(line)
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.update_state([Gtk.AccessibleState.CHECKED],
                            [Gtk.AccessibleTristate.TRUE if checked
                             else Gtk.AccessibleTristate.FALSE])

        def activate(_button) -> None:
            mark.set_checked(not mark.checked)
            button.update_state([Gtk.AccessibleState.CHECKED],
                                [Gtk.AccessibleTristate.TRUE if mark.checked
                                 else Gtk.AccessibleTristate.FALSE])
            on_toggle(mark.checked)

        button.connect("clicked", activate)
        return button, mark

    def _toggle_language(self, code: str, enabled: bool) -> None:
        if enabled:
            if code not in self.prefs.languages:
                self.prefs.languages += (code,)
        else:
            if len(self.prefs.languages) == 1:
                self.lang_checks[code].set_checked(True)
                Toast.show(self.host, "Keep at least one language", kind="warning")
                return
            self.prefs.languages = tuple(item for item in self.prefs.languages if item != code)
        save_preferences(self.prefs)
        Toast.show(self.host, "Languages saved", kind="saved")
