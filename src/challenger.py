#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Challenger selection as a modal card with a pushed page stack.

The chooser owns one session: pick a bundled challenger, press "Download &
use", watch progress, then see a plain success or a retryable error. "Bring
your own challenger" is a pushed page, entered from a quiet link under the
list. Both paths share the download and success widgets here; the worker and
the model files stay in ``downloads.py``.

The card is a Luma `Card` presented through `LayerHost.present_modal`, the same
shape as About's dialog. Its Back chevron and title follow the stack depth, one
scroller holds the pages and the footer stays put. Nothing is written to
preferences until a download action is pressed: Close, Escape and the header ✕
discard a pending choice and start no job.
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
    IconOnlyButton,
    Inset,
    LayerHost,
    ListEmptyState,
    ProgressLine,
    TextField,
    Toast,
    TypeLabel,
    icons,
    reduced_motion,
)

from downloads import DownloadManager  # noqa: E402
from models import (  # noqa: E402
    CURATED,
    RepoFile,
    challenger_by_id,
    fetch_repo_files,
    files_for,
    installed_label,
    is_installed,
    parse_repo,
    sherpa_files,
    size_label,
    sublabel,
)
from preferences import load_preferences, save_preferences  # noqa: E402
from sentences import available_languages, language_name  # noqa: E402

CUSTOM = "custom"
# One job at a time even if the card is dismissed and opened again: the worker
# outlives the visible page, so a new flow can never start a second job.
_MANAGER = DownloadManager()
_DISABLED_DOWNLOAD = (
    "Choose one encoder .onnx, one decoder .onnx and one tokens .txt first."
)


def should_pop(depth: int) -> bool:
    """Back/Esc steps inside a card only while a page lies below the current one."""
    return depth > 1


class DownloadStates(Gtk.Box):
    """The three states shared by the preset and custom download paths."""

    def __init__(self, host, *, on_continue, on_retry, on_back, on_cancel) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.host = host
        self.stack = Gtk.Stack()

        working = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.caption = TypeLabel("", role="lead", wrap=True)
        self.determinate = ProgressLine(0.0, size="hero", label="Challenger download")
        self.indeterminate = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.spinner = Gtk.Spinner()
        self.indeterminate_label = TypeLabel("", role="caption", wrap=True)
        self.indeterminate.append(self.spinner)
        self.indeterminate.append(self.indeterminate_label)
        # The step's primary action stays present but disabled while a job runs.
        self.busy_primary = Button(
            "Download & use", variant="key", sensitive=False,
            tooltip="A download is already running.",
        )
        self.cancel_button = Button("Cancel", variant="plain", icon="x", on_click=on_cancel)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.set_halign(Gtk.Align.END)
        row.append(self.busy_primary)
        row.append(self.cancel_button)
        for part in (self.caption, self.determinate, self.indeterminate, row):
            working.append(part)
        self.stack.add_named(working, "downloading")

        done = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.success_line = TypeLabel("", role="lead", wrap=True)
        done.append(self.success_line)
        self.success_note = TypeLabel("", role="body", wrap=True)
        self.success_note.set_visible(False)
        done.append(self.success_note)
        continue_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        continue_row.set_halign(Gtk.Align.END)
        continue_row.append(Button("Continue", variant="key", on_click=on_continue))
        done.append(continue_row)
        self.stack.add_named(done, "success")

        failed = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.error_line = TypeLabel("", role="lead", wrap=True)
        failed.append(self.error_line)
        error_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        error_row.set_halign(Gtk.Align.END)
        error_row.append(Button("Back", variant="plain", on_click=on_back))
        error_row.append(Button("Retry", variant="key", icon="rotate-ccw", on_click=on_retry))
        failed.append(error_row)
        self.stack.add_named(failed, "error")

        self.append(self.stack)

    def show_downloading(self, label: str, known_size: bool) -> None:
        """Determinate when the byte size is known, labelled otherwise."""
        self.determinate.set_visible(known_size)
        self.indeterminate.set_visible(not known_size)
        if known_size:
            self.determinate.set_fraction(0.0)
            self.caption.set_text(f"Downloading {label}…")
        else:
            self.indeterminate_label.set_text(f"Downloading {label}…")
            if reduced_motion():
                self.spinner.set_visible(False)
            else:
                self.spinner.set_visible(True)
                self.spinner.start()
        self.stack.set_visible_child_name("downloading")

    def set_fraction(self, fraction: float) -> None:
        self.determinate.set_fraction(fraction)

    def show_success(self, message: str, note: str = "") -> None:
        self.success_line.set_text(message)
        self.success_note.set_text(note)
        self.success_note.set_visible(bool(note))
        self.stack.set_visible_child_name("success")

    def show_error(self, message: str) -> None:
        self.error_line.set_text(message)
        self.stack.set_visible_child_name("error")

    def stop(self) -> None:
        self.spinner.stop()


class ChallengerFlow(Gtk.Box):
    """The chooser card: choose is the root; custom and progress are pushed."""

    CHOOSER_WIDTH = 560           # wide enough for panel rows and their detail
    SCROLL_CAP = 550              # -50px per request: 600 -> 550


    def __init__(self, host, *, on_discard, on_installed, on_continue,
                 completion_copy: str = "") -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.host = host
        self.on_discard = on_discard
        self.on_installed = on_installed
        self.on_continue = on_continue
        # Only onboarding has a completion step to name.
        self.completion_copy = completion_copy
        self.prefs = load_preferences()
        self.manager = _MANAGER
        self.pending = self._initial_choice()
        self.target: tuple[str, tuple[str, ...], str, str, str] | None = None
        self._pages: list[tuple[Gtk.Widget, str]] = []
        self._handle = None
        self._keys = None
        self._where: Gtk.Widget | None = None
        self._cap: int | None = None      # set by present(), from the window height

        self.card = Card(self, padded=True)
        self.card.add_css_class("lumaui-dialog")

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        back_glyph = "chevron-left"      # a card step, not a window trail Back
        self.back = IconOnlyButton(back_glyph, "Back", size="row",
                                   on_click=self._pop)
        self.back.set_visible(False)
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2,
                         hexpand=True)
        self.title = TypeLabel("Manage your challengers", role="title-1")
        self.subtitle = TypeLabel(
            "Pick a challenger to install for your rounds.", role="caption",
            wrap=True)
        titles.append(self.title)
        titles.append(self.subtitle)
        head.append(self.back)
        head.append(titles)
        # Header Info button: one button that shows all supported languages.
        # Per-row Info felt cluttered and the popover failed to map inside the
        # ScrolledWindow->Inset chain (grab conflict). Header anchor is top-most.
        self.header_info = IconOnlyButton("info", "Supported by Whisper", size="row",
                                          on_click=self._open_lang_popover)
        head.append(self.header_info)
        # No header ✕: the footer Close, Escape and the scrim dismiss the card.
        self.append(head)

        self.scroller = Gtk.ScrolledWindow(
            vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.scroller.set_min_content_height(0)
        self.scroller.set_propagate_natural_height(False)
        self.scroller.set_max_content_height(self.SCROLL_CAP)
        self.scroller.add_css_class("spitch-challenger-outer-scroller")
        self.states = Gtk.Stack()
        self.states.set_vexpand(True)
        # Pad inside the scrollable area, not the card: list rows keep clear
        # of the scroller's edges while the header and footer stay full width.
        self.states.set_margin_start(4)
        self.states.set_margin_end(4)
        self.scroller.set_child(self.states)
        # One scroller for the whole card: the header and footer stay put.
        self.append(self.scroller)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        footer.set_hexpand(True)
        self.custom_link = Button(
            "Bring your own challenger", variant="plain", icon="upload",
            on_click=self._open_custom)
        footer.append(self.custom_link)
        self.footer_spacer = Gtk.Box(hexpand=True)
        footer.append(self.footer_spacer)
        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        actions.set_halign(Gtk.Align.END)
        actions.append(Button("Close", variant="plain", on_click=self.dismiss))
        self.primary = Button("Download", variant="key", icon="download",
                              on_click=self._primary_action)
        actions.append(self.primary)
        self.actions = actions
        footer.append(actions)
        self.footer = footer
        self.append(footer)

        self.choose = self._build_choose()
        self.custom = CustomChallengerView(self, host)
        self.progress = DownloadStates(
            host,
            on_continue=self._continue,
            on_retry=self._retry,
            on_back=self._back,
            on_cancel=self._confirm_cancel,
        )
        self.set_body(self.choose, "Manage your challengers")

    # ---- page stack: set_body / push / pop / replace_top ------------------

    @property
    def depth(self) -> int:
        return len(self._pages)

    def _page(self, name: str) -> tuple[Gtk.Widget, str]:
        if name == "custom":
            return self.custom, "Bring your own challenger"
        if name == "progress":
            return self.progress, "Downloading challenger"
        return self.choose, "Manage your challengers"

    def _dismiss_info_popover(self) -> None:
        pop = getattr(self, '_info_popover', None)
        if pop is not None and pop.get_visible():
            pop.popdown()

    def set_body(self, child: Gtk.Widget, title: str) -> None:
        """Replace the stack with a single root page."""
        self._dismiss_info_popover()
        for page, _label in self._pages:
            if page.get_parent() is self.states:
                self.states.remove(page)
        self._pages.clear()
        self.states.add_child(child)
        self._pages.append((child, title))
        self.states.set_visible_child(child)
        self._sync_header()

    def push(self, child: Gtk.Widget, title: str) -> None:
        """Enter a deeper page; Back becomes visible in the header."""
        self.states.add_child(child)
        self._pages.append((child, title))
        self.states.set_visible_child(child)
        self._sync_header()
        self._focus_first()

    def pop(self) -> None:
        """Drop the top page and focus the first control of the one beneath."""
        self._dismiss_info_popover()
        if not should_pop(self.depth):
            return
        page, _label = self._pages.pop()
        self.states.set_visible_child(self._pages[-1][0])
        self.states.remove(page)
        self._sync_header()
        self._focus_first()

    def replace_top(self, child: Gtk.Widget, title: str | None = None) -> None:
        """Rebuild the top page after a change without moving the person deeper."""
        if not self._pages:
            self.set_body(child, title or "Manage your challengers")
            return
        old, old_title = self._pages[-1]
        self.states.add_child(child)
        self.states.set_visible_child(child)
        self.states.remove(old)
        self._pages[-1] = (child, title or old_title)
        self._sync_header()
        self._focus_first()

    def _sync_header(self) -> None:
        if not self._pages:
            return
        top, title = self._pages[-1]
        self.title.set_text(title)
        if top is self.custom:
            note = "Choose the model files from a public repository."
        elif top is self.progress:
            note = "Downloading a challenger for your rounds."
        else:
            note = "Pick a challenger to install for your rounds."
        self.subtitle.set_text(note)
        self.back.set_visible(should_pop(self.depth))
        self.footer.set_visible(top is self.choose)
        # Header info only on the choose page.
        self.header_info.set_visible(top is self.choose)
        self.card.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self._fit_scroller()

    def _fit_scroller(self) -> None:
        """Cap the list's scroll area, but let short pages keep their own height.

        A Gtk.Stack requests the height of its tallest child, so the list's cap
        would leave a lot of blank space behind the download steps. Measure the
        progress page instead: it holds all three states (working, success,
        error), so one short height fits each of them.
        Phone drawer gets an extra conservative cap via present().
        """
        if self._cap is None:
            return
        if self._pages and self._pages[-1][0] is self.progress:
            short = self.progress.get_preferred_size()[1].height
            # In drawer mode, also respect overall cap to avoid tall white space.
            if getattr(self, '_handle', None) is not None and getattr(self._handle, 'drawer', False):
                short = min(short, self._cap)
            self.scroller.set_min_content_height(0)
            self.scroller.set_max_content_height(short)
            self.scroller.set_size_request(-1, short)
        else:
            self.scroller.set_min_content_height(self._cap)
            self.scroller.set_max_content_height(self._cap)
            self.scroller.set_size_request(-1, self._cap)

    @staticmethod
    def _first_focusable(widget: Gtk.Widget) -> Gtk.Widget | None:
        child = widget.get_first_child()
        while child is not None:
            if child.get_visible() and child.is_sensitive():
                if child.get_focusable() and child.get_can_focus() and \
                        not isinstance(child, (Gtk.ScrolledWindow, Gtk.Viewport, Gtk.Label)):
                    return child
                found = ChallengerFlow._first_focusable(child)
                if found is not None:
                    return found
            child = child.get_next_sibling()
        return None

    def _focus_first(self) -> None:
        target = self._first_focusable(self._pages[-1][0])
        if target is not None:
            target.grab_focus()

    def _show_page(self, name: str) -> None:
        """Push a page, or pop back to it when it is already on the stack."""
        page, label = self._page(name)
        if any(top is page for top, _label in self._pages):
            while should_pop(self.depth) and self._pages[-1][0] is not page:
                self.pop()
        else:
            self.push(page, label)

    # ---- presenting and dismissing ---------------------------------------

    def present(self, where: Gtk.Widget, *, reset: bool = True) -> None:
        """Open the card over `where`'s window; Esc at the root discards."""
        self._where = where
        # The previous modal close sets can_target False with a delayed remove; re-enable before re-presenting.
        for w in (self.card, self, self.scroller, self.states, self.inset, self.inset_rows, self.inner_scroller, self.chooser_clamp):
            try:
                w.set_can_target(True)
                w.set_can_focus(True)
            except Exception:
                pass
        if reset:
            self.open()
        host = LayerHost.window_host(where)
        root = where.get_root()
        # Size from the window: a short window keeps the card clear of its
        # edges, a wide one gets the full 560px list. The clamp needs an
        # explicit request; its maximum alone does not widen the card.
        # Phone drawer: LayerHost uses DRAWER max_height_pct=72; cap our scroller tighter.
        is_drawer = False
        try:
            from luma_appkit.lumaui_tokens import DRAWER as _DRAWER_TOK
            is_drawer = True  # will be overwritten after present_modal, but pre-compute conservative
        except Exception:
            pass
        window_height = root.get_height() if root is not None else 0
        window_width = root.get_width() if root is not None else 0
        if window_height <= 0:
            cap = 200 if is_drawer else 300
        elif window_height < 500:
            cap = max(80, window_height - 220) if is_drawer else max(120, window_height - 180)
        else:
            cap = min(self.SCROLL_CAP, window_height - 200)
            if is_drawer:
                cap = min(cap, max(180, window_height * 72 // 100 - 160))
        self._cap = cap
        self._fit_scroller()
        side_room = 88 if 0 < window_width < 560 else 48
        width = min(self.CHOOSER_WIDTH, max(240, window_width - side_room)) \
            if window_width else self.CHOOSER_WIDTH
        self.chooser_clamp.set_size_request(width, -1)
        self._handle = host.present_modal(
            self.card, on_cancel=self._discard,
            initial_focus=self._first_focusable(self.choose),
        )
        if self._handle.drawer:
            # Phone drawer: extra tightening now that we know drawer=True and have real host height.
            try:
                host_h = host.get_height() if host is not None else window_height
                if host_h > 0:
                    tighter = max(160, int(host_h * 0.72) - 160)
                    self._cap = min(self._cap, tighter)
                    self._fit_scroller()
            except Exception:
                pass
            # Drawer footer stacking
            self.footer.set_orientation(Gtk.Orientation.VERTICAL)
            self.footer.set_spacing(4)
            self.footer_spacer.set_visible(False)
            self.actions.set_halign(Gtk.Align.END)
        # GTK calls the most recently added controller first. Add ours *after*
        # present_modal's CAPTURE Esc controller so at depth > 1 it sees Esc
        # first and consumes it; the modal's cancel then only sees a root Esc.
        # A controller on the card would be too late in the capture phase.
        if root is not None and self._keys is None:
            self._keys = Gtk.EventControllerKey(
                propagation_phase=Gtk.PropagationPhase.CAPTURE)
            self._keys.connect("key-pressed", self._root_key)
            root.add_controller(self._keys)

    def _root_key(self, _controller, keyval, _code, _state) -> bool:
        if keyval != 0xff1b or self._handle is None or self._handle.closed:
            return False                       # Gdk.KEY_Escape, numeric for probes
        if not should_pop(self.depth):
            return False                       # fall through to LumaUI cancel()
        self._pop()
        return True

    def _top_is_busy_download(self) -> bool:
        if not self._pages or self._pages[-1][0] is not self.progress:
            return False
        return self.manager.busy and \
            self.progress.stack.get_visible_child_name() == "downloading"

    def _pop(self, _button=None) -> None:
        """Header Back: confirm on a running job, else step back or dismiss."""
        if self._top_is_busy_download():
            self._confirm_cancel()
            return
        if should_pop(self.depth):
            self.pop()
        else:
            self.dismiss()

    def dismiss(self, _button=None) -> None:
        """Close and discard; a running job is confirmed first."""
        self._dismiss_info_popover()
        if self._top_is_busy_download():
            self._confirm_cancel()
            return
        self._finish()

    def close(self, _button=None) -> None:
        """Close after a completed install, with no cancel confirm needed."""
        self._finish()

    def _finish(self) -> None:
        self._dismiss_info_popover()
        if self._handle is None:
            return
        handle, self._handle = self._handle, None
        # cancel() closes the card then calls on_cancel, so button dismissal,
        # Escape and a phone scrim swipe all reach the same discard path.
        handle.cancel()

    def _discard(self) -> None:
        """on_cancel: save nothing, start no job, restore the caller's page."""
        self._dismiss_info_popover()
        self._handle = None
        self._detach_keys()
        self.progress.stop()
        if self.manager.busy:
            self.manager.cancel()
        self.set_body(self.choose, "Manage your challengers")
        self.pending = self._initial_choice()
        self.listing.set_selected(self.pending)
        self.on_discard()

    def _detach_keys(self) -> None:
        if self._keys is not None:
            root = self._keys.get_widget()
            if root is not None:
                root.remove_controller(self._keys)
            self._keys = None

    # ---- constructing the list -------------------------------------------

    def _initial_choice(self) -> str:
        item = challenger_by_id(self.prefs.challenger)
        return item.id if item is not None else CURATED[0].id

    def _build_lang_popover(self) -> Gtk.Popover:
        langs = available_languages()
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.set_margin_start(14)
        body.set_margin_end(14)
        body.set_margin_top(14)
        body.set_margin_bottom(14)
        body.append(TypeLabel("Supported by Whisper", role="title-2"))
        # Two-column grid, badge for shortcode, no em dashes.
        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        grid.set_column_homogeneous(False)
        for idx, code in enumerate(langs):
            try:
                name = language_name(code)
            except ValueError:
                name = code
            # Badge for shortcode using Luma's count pill styling
            badge = Gtk.Label(label=code)
            badge.add_css_class("lumaui-count")
            badge.set_halign(Gtk.Align.START)
            badge.set_valign(Gtk.Align.CENTER)
            # Row label is native name (plain Label, not TypeLabel's inner label
            # which already has a parent).
            text = Gtk.Label(label=name, xalign=0.0)
            text.set_halign(Gtk.Align.START)
            text.set_valign(Gtk.Align.CENTER)
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row_box.append(badge)
            row_box.append(text)
            col = idx % 2
            row = idx // 2
            grid.attach(row_box, col, row, 1, 1)
        body.append(grid)
        popover = Gtk.Popover(has_arrow=False, autohide=True)
        popover.set_position(Gtk.PositionType.BOTTOM)
        popover.set_child(body)
        return popover

    def _open_lang_popover(self, _button=None) -> None:
        # Anchored directly to the header Info button, like LumaUI Tooltip
        # (content_tooltip.py: set_parent(widget) + popup()).
        # The button lives outside the Inset scroller, so it maps reliably
        # inside the LayerHost modal; previous per-row buttons failed because
        # they were inside ScrolledWindow->Inset (grab conflict).
        if self._info_popover is None:
            self._info_popover = self._build_lang_popover()
        popover = self._info_popover
        if popover.get_visible():
            popover.popdown()
            return
        if popover.get_parent() is not self.header_info:
            if popover.get_parent() is not None:
                try:
                    popover.unparent()
                except Exception:
                    pass
            popover.set_parent(self.header_info)
        popover.popup()

    def _build_choose(self) -> Gtk.Widget:

        # The chooser is an Inset well, like Depot's message patterns detail.
        # The inset is the static darker box; only its content scrolls.
        # This matches the second screenshot's structure: a fixed rounded well
        # that stays put while rows move inside it. The info action lives in
        # its own column outside the radio so its handler is never overlaid.
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.set_vexpand(True)
        box.set_margin_top(4)

        self.chooser_clamp = Adw.Clamp(maximum_size=self.CHOOSER_WIDTH,
                                       tightening_threshold=self.CHOOSER_WIDTH)

        # Static inset well - does not move, owns the corners.
        self.inset = Inset(padding="list")
        self.inset.add_css_class("spitch-challenger-well")
        self.inset.set_hexpand(True)
        self.inset.set_vexpand(True)

        # Internal scroller: only rows scroll, inset stays static.
        self.inner_scroller = Gtk.ScrolledWindow(
            vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER,
            vscrollbar_policy=Gtk.PolicyType.AUTOMATIC)
        self.inner_scroller.set_propagate_natural_height(False)
        self.inner_scroller.set_min_content_height(0)
        self.inner_scroller.set_max_content_height(self.SCROLL_CAP)
        self.inner_scroller.add_css_class("spitch-challenger-scroller")

        self.inset_rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.inset_rows.set_hexpand(True)
        self.inner_scroller.set_child(self.inset_rows)
        self.inset.append(self.inner_scroller)

        # Single header-anchored popover for supported languages.
        self._info_popover: Gtk.Popover | None = None
        self._choice_wrappers: dict[str, Gtk.Widget] = {}
        self.buttons: dict[str, Gtk.Button] = {}

        for item in CURATED:
            # Use Luma's native choice-row styling directly (no custom wrapper chip).
            # Selection is the filled radio indicator + Luma's own .on background.
            wrapper = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            wrapper.set_hexpand(True)
            wrapper.set_valign(Gtk.Align.CENTER)
            wrapper.add_css_class("lumaui-panel-row")

            btn = Gtk.Button(accessible_role=Gtk.AccessibleRole.RADIO)
            btn.add_css_class("lumaui-choice-row")
            btn.set_hexpand(True)
            btn.set_halign(Gtk.Align.FILL)

            line = Gtk.Box()
            line.add_css_class("lumaui-choice-content")
            indicator = Gtk.Box(valign=Gtk.Align.START)
            indicator.add_css_class("lumaui-choice-indicator")
            line.append(indicator)

            copy = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, spacing=2)
            copy.append(TypeLabel(item.name, role="choice_title"))
            copy.append(TypeLabel(sublabel(item), role="choice_panel_detail", wrap=False))
            copy.append(TypeLabel(item.description, role="caption", wrap=True))
            line.append(copy)

            mark = Gtk.Box()
            mark.set_accessible_role(Gtk.AccessibleRole.IMG)
            mark.update_property([Gtk.AccessibleProperty.LABEL], ["Downloaded"])
            mark.append(icons.image("check", pixel_size=16))
            mark.set_visible(is_installed(item.repo, files_for(item)))
            mark.set_valign(Gtk.Align.CENTER)
            line.append(mark)
            setattr(self, f"mark_{item.id.replace('.', '_')}", mark)

            btn.set_child(line)
            btn.update_property([Gtk.AccessibleProperty.LABEL], [item.name])
            btn.update_property([Gtk.AccessibleProperty.DESCRIPTION], [sublabel(item)])
            # CHECKED state must be int, not Tristate enum (gtk-accessible-state-types).
            btn.update_state([Gtk.AccessibleState.CHECKED], [0])
            btn.connect("clicked", lambda _b, k=item.id: self._select(k))

            wrapper.append(btn)
            self.buttons[item.id] = btn
            self._choice_wrappers[item.id] = wrapper
            self.inset_rows.append(wrapper)

        class _Facade:
            def __init__(self, outer):
                self._outer = outer
                self.buttons = outer.buttons
            def set_selected(self, key, *, notify=False):
                self._outer._set_selected_visual(key)

        self.listing = _Facade(self)
        self._set_selected_visual(self.pending)

        self.chooser_clamp.set_child(self.inset)
        box.append(self.chooser_clamp)
        return box

    def _set_selected_visual(self, key: str) -> None:
        for cid, wrapper in self._choice_wrappers.items():
            active = cid == key
            btn = self.buttons[cid]
            (wrapper.add_css_class if active else wrapper.remove_css_class)("on")
            (btn.add_css_class if active else btn.remove_css_class)("on")
            # Only the selected row is focusable, matching Luma's ChoiceList.
            btn.set_focusable(active)
            # Accessible CHECKED must be int (see gtk-accessible-state-types).
            checked_int = 1 if active else 0
            btn.update_state([Gtk.AccessibleState.CHECKED], [checked_int])
            wrapper.update_state([Gtk.AccessibleState.CHECKED], [checked_int])

    @staticmethod
    def _copy_box(row: Gtk.Widget) -> Gtk.Box:
        return Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

    def _add_row_details(self) -> None:
        return


    def _refresh_marks(self) -> None:
        for item in CURATED:
            mark = getattr(self, f"mark_{item.id.replace('.', '_')}")
            mark.set_visible(is_installed(item.repo, files_for(item)))
        self._sync_footer()

    def _sync_footer(self) -> None:
        """The primary action says Download until the chosen files are there."""
        item = challenger_by_id(self.pending)
        installed = item is not None and is_installed(item.repo, files_for(item))
        self.primary.set_label("Continue" if installed else "Download")

    def _primary_action(self, _button=None) -> None:
        """Download a new challenger, or continue with one already installed."""
        if self.manager.busy:
            return
        item = challenger_by_id(self.pending)
        if item is not None and is_installed(item.repo, files_for(item)):
            self.prefs = load_preferences()
            self.prefs.challenger = item.id
            save_preferences(self.prefs)
            self._continue()
            return
        self._download_use()

    # ---- selection and dismissal -----------------------------------------

    def open(self) -> None:
        """Enter the card at the list, with the saved choice and footer ready."""
        self._dismiss_info_popover()
        self.set_body(self.choose, "Manage your challengers")
        self.pending = self._initial_choice()
        self.listing.set_selected(self.pending)
        self._refresh_marks()

    def _select(self, key: str) -> None:
        if self.manager.busy:
            return
        self.pending = key
        self._set_selected_visual(key)
        self._sync_footer()

    def _open_custom(self, _button=None) -> None:
        if self.manager.busy:
            return
        self._show_page("custom")

    def _back_to_choose(self, _button=None) -> None:
        self._show_page("choose")

    def _back(self, _button=None) -> None:
        origin = self.target[4] if self.target is not None else "choose"
        self._show_page(origin)

    def _retry(self, _button=None) -> None:
        if self.target is None or self.manager.busy:
            return
        repo, files, label, size_text, origin = self.target
        self._start_download(repo, files, label, size_text, origin)

    def _continue(self, _button=None) -> None:
        # Continue is a real choice, not a dismissal: close the card (which
        # restores focus to the opener) and then hand over to the caller.
        handle, self._handle = self._handle, None
        self._detach_keys()
        if handle is not None:
            handle.close()
        self.on_continue()

    # ---- downloading ------------------------------------------------------

    def _download_use(self, _button=None) -> None:
        if self.manager.busy:
            return
        item = challenger_by_id(self.pending)
        if item is None:
            return
        self.prefs = load_preferences()
        self.prefs.challenger = item.id
        save_preferences(self.prefs)
        self._start_download(item.repo, files_for(item), item.name,
                             sublabel(item), "choose")

    def _start_download(self, repo: str, files, label: str, size_text: str,
                        origin: str) -> None:
        names = tuple(files)
        self.target = (repo, names, label, size_text, origin)
        if not self.manager.start(
            repo, names,
            on_progress=self._progress,
            on_state=self._from_worker,
        ):
            return
        # An empty size string means the byte total was never published, so the
        # progress has a labelled spinner instead of a misleading fraction.
        self.progress.show_downloading(label, bool(size_text))
        self._fit_scroller()
        self._show_page("progress")

    def _progress(self, fraction: float, _name: str) -> None:
        GLib.idle_add(self._show_progress, fraction)

    def _show_progress(self, fraction: float) -> bool:
        self.progress.set_fraction(fraction)
        return False

    def _from_worker(self, state: str, message: str) -> None:
        GLib.idle_add(self._download_state, state, message)

    def _download_state(self, state: str, message: str) -> bool:
        if state in ("downloading", "paused"):
            return False
        self.progress.stop()
        if self.target is None:
            return False
        _repo, _files, label, size_text, _origin = self.target
        if state == "cancelled":
            Toast.show(self.host, "Download stopped", kind="warning")
            self.manager.reset()
            self._refresh_marks()
            self._back()
        elif state == "error":
            self.progress.show_error(f"Could not download {label}. {message}")
            self._fit_scroller()          # error text can wrap taller than the work row
            self.manager.reset()
        elif state == "done":
            if self.prefs.challenger == CUSTOM:
                confirmation = f"{label} installed"
            else:
                item = challenger_by_id(self.prefs.challenger)
                confirmation = f"{item.name} installed" if item else f"{label} installed"
            self.progress.show_success(confirmation, self.completion_copy)
            self._fit_scroller()
            self.manager.reset()
            self._refresh_marks()
            self.on_installed()
        return False

    def _confirm_cancel(self) -> None:
        # LayerHost holds one modal at a time: set ours aside quietly so the
        # confirm can use the same layer, then put the card back on the answer.
        # Without this the confirm would replace the card and orphan its job.
        where = self._where or self.host
        handle, self._handle = self._handle, None
        self._detach_keys()
        if handle is not None:
            handle.close(quiet=True)

        def restore(*_args) -> None:
            if where.get_root() is not None:
                self.present(where, reset=False)

        def stop(_checked) -> None:
            self.manager.cancel()
            restore()

        DestructiveDialog.ask(
            where,
            title="Stop this download?",
            body="Partial files are removed. Nothing is installed.",
            action="Stop download",
            on_confirm=stop,
            on_cancel=restore,
        )


class CustomChallengerView(Gtk.Box):
    """Bring your own challenger: find files, choose them, then download."""

    def __init__(self, flow: ChallengerFlow, host) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.flow = flow
        self.host = host
        self.files: tuple[RepoFile, ...] = ()
        self.checks: dict[str, Checkbox] = {}
        self.selected: tuple[str, ...] = ()
        self.valid = False
        self.find_state = "idle"

        self.append(TypeLabel("Bring your own challenger", role="title-2"))
        self.append(TypeLabel(
            "Enter a public Hugging Face id, then choose its model files. Spitch only accept ONNX-based models.",
            role="body", wrap=True,
        ))
        self.repo_input = TextField(
            "Hugging Face model", placeholder="publisher/model",
            hint="Public models only, no token is needed.",
            on_activate=lambda _text: self._lookup(),
        )
        self.append(self.repo_input)

        find_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.find_button = Button("Find files", variant="fill", on_click=self._lookup)
        self.find_spinner = Gtk.Spinner()
        self.find_spinner.set_visible(False)
        find_row.append(self.find_button)
        find_row.append(self.find_spinner)
        self.append(find_row)

        self.status = TypeLabel("Enter a model id to see its files.",
                                role="caption", wrap=True)
        self.append(self.status)
        self.list_box = Inset(padding="list")
        self.empty = ListEmptyState("")
        self.empty.set_visible(False)
        self.file_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.list_box.append(self.empty)
        self.list_box.append(self.file_box)
        self.append(self.list_box)

        self.reason = TypeLabel(_DISABLED_DOWNLOAD, role="caption", wrap=True)
        self.append(self.reason)
        self.download_button = Button(
            "Download selected files", variant="key", sensitive=False,
            tooltip=_DISABLED_DOWNLOAD, on_click=self._download_selected,
        )
        self.download_button.update_property(
            [Gtk.AccessibleProperty.DESCRIPTION], [_DISABLED_DOWNLOAD],
        )
        self.append(self.download_button)
        self.append(Button("Back to challengers", variant="plain",
                           on_click=flow._back_to_choose))

    @staticmethod
    def _mb_label(size: int) -> str:
        return size_label(round(size / 1_000_000))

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
        button.update_state([Gtk.AccessibleState.CHECKED], [int(checked)])

        def activate(_button) -> None:
            mark.set_checked(not mark.checked)
            button.update_state([Gtk.AccessibleState.CHECKED], [int(mark.checked)])
            on_toggle(mark.checked)

        button.connect("clicked", activate)
        return button, mark

    def _lookup(self) -> None:
        if self.flow.manager.busy or self.find_state == "loading":
            return
        try:
            repo = parse_repo(self.repo_input.text)
        except ValueError as exc:
            self.find_state = "error"
            self.status.set_text(str(exc))
            Toast.show(self.host, str(exc), kind="error")
            return
        self.repo_input.text = repo
        self.find_state = "loading"
        self.status.set_text(f"Looking up files in {repo}…")
        self.find_button.set_sensitive(False)
        self.find_spinner.set_visible(not reduced_motion())
        if not reduced_motion():
            self.find_spinner.start()
        self.empty.set_visible(False)
        self._clear(self.file_box)
        self.checks.clear()

        def work() -> None:
            try:
                found = fetch_repo_files(repo)
            except ValueError as exc:
                GLib.idle_add(self._lookup_done, repo, (), str(exc))
            else:
                GLib.idle_add(self._lookup_done, repo, found, "")

        threading.Thread(target=work, daemon=True).start()

    def _lookup_done(self, repo: str, files: tuple[RepoFile, ...], error: str) -> None:
        self.find_spinner.stop()
        self.find_spinner.set_visible(False)
        self.find_button.set_sensitive(True)
        self.files = files
        self.selected = ()
        self.valid = False
        self._clear(self.file_box)
        self.checks.clear()
        self._set_download_state()
        if error:
            self.find_state = "error"
            self.status.set_text(f"Could not list {repo}: {error}")
            Toast.show(self.host, "Could not find files", kind="error")
            return
        if not files:
            self.find_state = "empty"
            self.status.set_text("")
            self.empty.set_text(f"No files found in {repo}.")
            self.empty.set_visible(True)
            return
        self.find_state = "found"
        self.status.set_text(
            "Choose one encoder .onnx, one decoder .onnx and one tokens .txt."
        )
        for item in files:
            row, mark = self._check_row(
                item.name, False,
                lambda _checked, name=item.name: self._toggle(name),
                note=self._mb_label(item.size) if item.size else None,
            )
            self.checks[item.name] = mark
            self.file_box.append(row)

    def _toggle(self, _name: str) -> None:
        selected = tuple(name for name, mark in self.checks.items() if mark.checked)
        try:
            sherpa_files(selected)
        except ValueError as exc:
            self.selected = ()
            self.valid = False
            self.status.set_text(str(exc))
        else:
            self.selected = selected
            self.valid = True
            total = sum(item.size for item in self.files if item.name in selected)
            size = self._mb_label(total) if total else "sizes not listed"
            self.status.set_text(f"3 files ready · {size}.")
        self._set_download_state()

    def _set_download_state(self) -> None:
        reason = _DISABLED_DOWNLOAD if not self.valid else "Files selected."
        self.reason.set_text(reason)
        self.download_button.set_sensitive(self.valid and not self.flow.manager.busy)
        self.download_button.set_tooltip_text(reason)
        self.download_button.update_property(
            [Gtk.AccessibleProperty.DESCRIPTION], [reason],
        )

    def _download_selected(self) -> None:
        if self.flow.manager.busy or not self.valid:
            return
        try:
            repo = parse_repo(self.repo_input.text)
            encoder, decoder, tokens = sherpa_files(self.selected)
        except ValueError as exc:
            self.status.set_text(str(exc))
            return
        files = (encoder, decoder, tokens)
        prefs = load_preferences()
        prefs.challenger = CUSTOM
        prefs.byo_repo = repo
        prefs.byo_files = files
        save_preferences(prefs)
        self.flow.prefs = prefs
        total = sum(item.size for item in self.files if item.name in files)
        size = self._mb_label(total) if total else ""
        self.flow._start_download(repo, files, repo, size, "custom")
