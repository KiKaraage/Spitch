#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The challenger chooser as a reusable modal dialog.

Settings and onboarding both need the same flow: pick one of the curated
voices (or bring your own model), press Download, watch progress with
pause/cancel, and delete the files again. That flow used to be inlined in
SettingsView. It lives here now so either caller can present it over its
window with::

    dialog = ChallengerDialog.ask(where, host, on_close=refresh)
    dialog.close()

LumaUI 0.1 has no general content-dialog part: its `DestructiveDialog` is for a
short question, not a page of choices. The kit's `LayerHost.present_modal()` is
the modal primitive, so the dialog is a composed Luma `Card` presented through
that host. Selecting still only selects; every download is an explicit press.
The worker and the model files stay in `downloads.py`.
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    Checkbox,
    ChoiceList,
    DestructiveDialog,
    Inset,
    LayerHost,
    ProgressLine,
    TextField,
    Toast,
    TypeLabel,
)
from luma_appkit.lumaui_tokens import DIALOG, DRAWER  # noqa: E402

from downloads import DownloadManager, installed_size, remove_model  # noqa: E402
from models import (  # noqa: E402
    CURATED,
    RepoFile,
    challenger_by_id,
    fetch_repo_files,
    files_for,
    is_installed,
    parse_repo,
    sherpa_files,
    size_label,
)
from preferences import load_preferences, save_preferences  # noqa: E402

CUSTOM = "custom"
# One download at a time even if the dialog is dismissed and opened again:
# the worker outlives the visible card, so a second card must see it as busy.
_SHARED_MANAGER = DownloadManager()
_CONTENT_WIDTH = 2 * DIALOG["width"]


class ChallengerDialog(Card):
    """A modal card that owns one challenger-choosing session."""

    def __init__(self, host, on_close=None) -> None:
        super().__init__()
        self.set_accessible_role(Gtk.AccessibleRole.DIALOG)
        self.host = host
        self.on_close = on_close
        self.where: Gtk.Widget | None = None
        self.handle = None
        self._closed = False

        self.prefs = load_preferences()
        self.byo_files: tuple[RepoFile, ...] = ()
        self.byo_checks: dict[str, Checkbox] = {}
        self.byo_selected: tuple[str, ...] = ()
        self.byo_valid = False
        self.manager = _SHARED_MANAGER
        self._active_label = ""

        self.append(TypeLabel("Choose your challenger", role="title-1"))
        self.append(TypeLabel(
            "Pick a voice, then press Download. Choosing never downloads by itself.",
            role="body", wrap=True,
        ))

        self.scroller = Gtk.ScrolledWindow(vexpand=True,
                                           hscrollbar_policy=Gtk.PolicyType.NEVER)
        # A Luma card supplies its own inner padding; the clamp only caps how
        # wide the words and the choice rows may grow on a large window.
        self.clamp = Adw.Clamp(maximum_size=_CONTENT_WIDTH,
                               tightening_threshold=_CONTENT_WIDTH)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.clamp.set_child(self.content)
        self.scroller.set_child(self.clamp)
        self.append(self.scroller)

        self.close_button = Button("Close", variant="fill", on_click=self.close)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        footer.set_halign(Gtk.Align.END)
        footer.append(self.close_button)
        self.append(footer)

        # Built before the detail card because _render_detail() refreshes every
        # download button's sensitivity, including this one.
        self.byo_download_button = Button(
            "Download selected files", variant="fill", on_click=self._download_byo,
            sensitive=False,
        )
        self._build_challengers()
        self._build_custom()

    # ---- presenting and dismissing ---------------------------------------

    @classmethod
    def ask(cls, where: Gtk.Widget, host, on_close=None) -> "ChallengerDialog":
        """Present the modal over the window `where` belongs to.

        `host` is the ToastHost that carries outcome toasts. `on_close`, when
        given, runs once when the dialog is dismissed by any route.
        """
        dialog = cls(host, on_close)
        dialog.present(where)
        return dialog

    def present(self, where: Gtk.Widget) -> None:
        self.where = where
        modal_host = LayerHost.window_host(where)
        if modal_host.get_height() > 0:
            self._fit_to(modal_host.get_height())
        self.handle = modal_host.present_modal(
            self, on_cancel=self._cancelled, initial_focus=self.close_button,
        )
        # A dialog asked for before the window is laid out has a zero-height
        # host at first; fit again once it has a real allocation.
        self.add_tick_callback(self._fit_when_allocated)

    def _fit_when_allocated(self, _widget, _clock) -> bool:
        host = self.handle.host if self.handle is not None else None
        if host is None or host.get_height() <= 0:
            return True
        self._fit_to(host.get_height())
        return False

    def _fit_to(self, height: int) -> None:
        # Match the kit's own drawers: the words scroll inside a bounded card
        # so Close stays reachable at 360 px high, with a real viewport above.
        share = DRAWER["max_height_pct"] / 100
        cap = max(160, int(height * share) - 88)
        self.scroller.set_max_content_height(cap)
        self.scroller.set_size_request(-1, cap)

    def close(self) -> None:
        """Dismiss the dialog. Escape, Close and this call all tell the owner."""
        if self.handle is not None and not self.handle.closed:
            self.handle.cancel()
        else:
            self._notify_close()

    def _cancelled(self) -> None:
        self._notify_close()

    def _notify_close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.on_close is not None:
            self.on_close()

    def _reopen(self) -> None:
        """Return to the chooser after a nested delete confirm steps aside."""
        if self.where is None or self.where.get_root() is None:
            return
        ChallengerDialog.ask(self.where, self.host, self.on_close)

    # ---- Bundled challengers ---------------------------------------------

    def _build_challengers(self) -> None:
        self.choice_slot = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.content.append(self.choice_slot)
        self._render_choices()

        self.detail = Inset(padding="card")
        self.detail_title = TypeLabel("", role="title-2")
        self.detail_body = TypeLabel("", role="body", wrap=True)
        self.detail_body.set_hexpand(True)
        self.detail_files = TypeLabel("", role="caption", wrap=True)
        self.detail_state = TypeLabel("", role="caption", wrap=True)
        for label in (self.detail_title, self.detail_body, self.detail_files,
                      self.detail_state):
            self.detail.append(label)

        # One key and one danger button, as LumaUI asks. They swap sensitivity
        # with whether the files are on the device; the pause/cancel pair only
        # appears while a job is running.
        self.detail_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.download_button = Button(
            "Download challenger", variant="key", icon="download",
            on_click=self._download_current, sensitive=False,
        )
        self.delete_button = Button(
            "Delete files", variant="danger", icon="trash-2",
            on_click=self._confirm_delete, sensitive=False,
        )
        self.detail_actions.append(self.download_button)
        self.detail_actions.append(self.delete_button)
        self.detail.append(self.detail_actions)
        self.content.append(self.detail)
        self._render_detail()

        self.progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.progress_box.set_visible(False)
        self.progress = ProgressLine(0.0, size="hero", label="Challenger download")
        self.progress_caption = TypeLabel("", role="caption", wrap=True)
        self.active_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.pause_button = Button("Pause", variant="fill", icon="pause",
                                   on_click=self._toggle_pause)
        self.cancel_button = Button("Cancel", variant="plain",
                                    on_click=self._cancel_download)
        self.active_actions.append(self.pause_button)
        self.active_actions.append(self.cancel_button)
        self.active_actions.set_visible(False)
        for widget in (self.progress, self.progress_caption, self.active_actions):
            self.progress_box.append(widget)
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

    def _target(self):
        """The selected challenger as (repo, files, label, registered size text)."""
        chosen = challenger_by_id(self.prefs.challenger)
        if chosen is not None:
            files = files_for(chosen)
            return chosen.repo, files, chosen.name, size_label(chosen.size_mb)
        repo = self.prefs.byo_repo
        files = self.prefs.byo_files
        if not (repo and files):
            return None
        sizes = {item.name: item.size for item in self.byo_files}
        total = sum(sizes.get(name, 0) for name in files)
        registered = self._mb_label(total) if total else "sizes shown by Find files"
        return repo, files, repo, registered

    def _render_detail(self) -> None:
        chosen = challenger_by_id(self.prefs.challenger)
        target = self._target()
        if chosen is not None:
            self.detail_title.set_text(chosen.name)
            self.detail_body.set_text(
                f"{chosen.description} {chosen.hint}. {chosen.languages}. {size_label(chosen.size_mb)}."
            )
        elif target is not None:
            self.detail_title.set_text("Custom challenger")
            self.detail_body.set_text(
                f"{self.prefs.byo_repo} · sherpa-onnx ONNX model."
            )
        else:
            self.detail_title.set_text("Custom challenger")
            self.detail_body.set_text("No custom challenger yet.")
        if target is None:
            self.detail_files.set_text("")
            self.detail_state.set_text(
                "Find files, choose the three model files, then download them below."
            )
        else:
            _repo, files, _label, registered = target
            self.detail_files.set_text(f"Files needed: {', '.join(files)} · {registered}.")
            if is_installed(_repo, files):
                self.detail_state.set_text(
                    f"Ready on this device · {self._mb_label(installed_size(_repo, files))} "
                    "installed, no download needed."
                )
            else:
                self.detail_state.set_text(
                    "Not downloaded yet, press Download when you're ready."
                )
        self._refresh_actions()

    def _refresh_actions(self) -> None:
        busy = self.manager.busy
        target = self._target()
        ready = bool(target and is_installed(target[0], target[1]))
        self.download_button.set_sensitive(bool(target) and not ready and not busy)
        self.delete_button.set_sensitive(ready and not busy)
        byo_ready = bool(self.prefs.byo_repo and self.prefs.byo_files and
                         is_installed(self.prefs.byo_repo, self.prefs.byo_files))
        self.byo_download_button.set_sensitive(
            not busy and self.byo_valid and not byo_ready
        )

    def _choose(self, key: str) -> None:
        if self.manager.busy:
            return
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
        # Selecting never downloads: the person presses Download in the card.
        ready = is_installed(chosen.repo, files_for(chosen))
        Toast.show(self.host,
                   f"{chosen.name} selected" if ready else f"{chosen.name} selected · not downloaded",
                   kind="place")

    def _download_current(self) -> None:
        if self.manager.busy:
            return
        target = self._target()
        if target is None:
            Toast.show(self.host, "Choose a challenger first", kind="warning")
            return
        repo, files, label, _registered = target
        self._download(repo, files, label)

    # ---- Bring your own challenger ---------------------------------------

    def _build_custom(self) -> None:
        self.content.append(TypeLabel("Bring your own challenger", role="title-1"))
        self.content.append(TypeLabel(
            "Enter a public Hugging Face model id, then choose its sherpa-onnx "
            "ONNX and token files.", role="body", wrap=True,
        ))
        self.repo_input = TextField(
            "Hugging Face model", placeholder="publisher/model",
            hint="Public models only, no token is needed.",
            on_activate=lambda _text: self._lookup_files(),
        )
        self.content.append(self.repo_input)
        find_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.find_button = Button("Find files", variant="fill", on_click=self._lookup_files)
        find_row.append(self.find_button)
        self.content.append(find_row)

        self.byo_status = TypeLabel("", role="caption", wrap=True)
        self.content.append(self.byo_status)
        self.byo_box = Inset(padding="list")
        self.content.append(self.byo_box)
        self.content.append(self.byo_download_button)

    @staticmethod
    def _mb_label(size: int) -> str:
        return f"{size / 1_000_000:.1f} MB"

    @staticmethod
    def _clear(widget: Gtk.Widget) -> None:
        child = widget.get_first_child()
        while child is not None:
            child.unparent()
            child = widget.get_first_child()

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

    def _lookup_files(self) -> None:
        if self.manager.busy:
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
        self.byo_valid = False
        if error:
            self.byo_status.set_text(f"Could not list {repo}: {error}")
            Toast.show(self.host, "Could not find that model", kind="error")
            self._refresh_actions()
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
        self._refresh_actions()

    def _byo_toggle(self, _name: str) -> None:
        selected = tuple(name for name, mark in self.byo_checks.items() if mark.checked)
        try:
            sherpa_files(selected)
        except ValueError as exc:
            self.byo_selected = ()
            self.byo_valid = False
            self.byo_status.set_text(str(exc))
            self._refresh_actions()
            return
        self.byo_selected = selected
        self.byo_valid = True
        total = sum(item.size for item in self.byo_files if item.name in selected)
        self.byo_status.set_text(
            f"sherpa-onnx files ready · {self._mb_label(total) if total else 'files selected'}."
        )
        self._refresh_actions()

    def _download_byo(self) -> None:
        if self.manager.busy:
            return
        try:
            repo = parse_repo(self.repo_input.text)
            encoder, decoder, tokens = sherpa_files(self.byo_selected)
        except ValueError as exc:
            Toast.show(self.host, str(exc), kind="error")
            return
        files = (encoder, decoder, tokens)
        self.prefs.challenger = CUSTOM
        self.prefs.byo_repo = repo
        self.prefs.byo_files = files
        save_preferences(self.prefs)
        self._render_choices()
        self._render_detail()
        self._download(repo, files, repo)

    # ---- Shared download flow -------------------------------------------

    def _download(self, repo: str, files, label: str) -> None:
        if not self.manager.start(
            repo, files,
            on_progress=self._progress,
            on_state=lambda state, message: self._from_worker(state, message, label),
        ):
            return
        self._active_label = label
        self.choice_slot.set_sensitive(False)
        self.byo_box.set_sensitive(False)
        self.repo_input.set_sensitive(False)
        self.find_button.set_sensitive(False)
        self._refresh_actions()
        self.progress_box.set_visible(True)
        self.active_actions.set_visible(True)
        self.pause_button.set_sensitive(True)
        self.cancel_button.set_sensitive(True)
        self.pause_button.set_label_text("Pause")
        self.progress.set_fraction(0.0)
        self.progress_caption.set_text(f"Downloading {label}…")

    def _progress(self, fraction: float, name: str) -> None:
        GLib.idle_add(self._show_progress, fraction, name)

    def _show_progress(self, fraction: float, name: str) -> bool:
        self.progress.set_fraction(fraction)
        if not self.manager.paused:
            self.progress_caption.set_text(f"Downloading {name}…")
        return False

    def _from_worker(self, state: str, message: str, label: str) -> None:
        GLib.idle_add(self._download_state, state, message, label)

    def _download_state(self, state: str, message: str, label: str) -> bool:
        if state == "downloading":
            return False
        if state == "paused":
            self.pause_button.set_label_text("Resume")
            self.progress_caption.set_text(f"Paused · {label}")
            return False
        self.active_actions.set_visible(False)
        self.choice_slot.set_sensitive(True)
        self.byo_box.set_sensitive(True)
        self.repo_input.set_sensitive(True)
        self.find_button.set_sensitive(True)
        if state == "cancelled":
            self.progress.set_fraction(0.0)
            self.progress_caption.set_text(f"{label} download stopped")
            Toast.show(self.host, "Download stopped", kind="warning")
        elif state == "error":
            self.progress.set_fraction(0.0)
            self.progress_caption.set_text(f"Download failed: {message}")
            Toast.show(self.host, "Download failed", kind="error")
        elif state == "done":
            self.progress.set_fraction(1.0)
            self.progress_caption.set_text(f"{label} downloaded")
            Toast.show(self.host, f"{label} downloaded", kind="downloaded")
        self.manager.reset()
        self._render_choices()  # the row's Ready/Not downloaded detail changes
        self._render_detail()
        return False

    def _toggle_pause(self) -> None:
        if self.manager.paused:
            if self.manager.resume():
                self.pause_button.set_label_text("Pause")
                self.progress_caption.set_text(f"Downloading {self._active_label}…")
            return
        if self.manager.pause():
            self.pause_button.set_label_text("Resume")
            self.progress_caption.set_text(f"Paused · {self._active_label}")
            Toast.show(self.host, "Download paused", kind="paused")

    def _cancel_download(self) -> None:
        if self.manager.cancel():
            self.pause_button.set_sensitive(False)
            self.cancel_button.set_sensitive(False)
            self.progress_caption.set_text(f"Stopping {self._active_label}…")

    def _confirm_delete(self) -> None:
        if self.manager.busy:
            return
        target = self._target()
        if target is None:
            return
        repo, files, label, _registered = target
        # The kit allows one modal per window host: the confirm quietly takes
        # this card's place. Tell the owner now, and come back after the answer.
        self._notify_close()
        DestructiveDialog.ask(
            self.where,
            title=f"Delete {label}?",
            body="Its model files leave this device. You can download them again.",
            action="Delete",
            on_confirm=lambda _checked: self._delete(repo, files, label),
            on_cancel=self._reopen,
        )

    def _delete(self, repo: str, files, label: str) -> None:
        removed = remove_model(repo, files)
        if removed:
            Toast.show(self.host, f"{label} deleted", kind="deleted")
        else:
            Toast.show(self.host, "No files to delete", kind="warning")
        self._reopen()
