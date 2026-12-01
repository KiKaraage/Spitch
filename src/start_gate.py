#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The start gate: choose challenge mode, languages, level (Level 1..5) and challenger."""

from __future__ import annotations

from dataclasses import replace

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Pango, Gtk  # noqa: E402

from luma_appkit.lumaui_tokens import MESSAGE_BUBBLE  # noqa: E402

from luma_appkit import Button, Card, IconOnlyButton, Inset, LayerHost, ModeSwitch, TypeLabel, reduced_motion

from challenger import CUSTOM  # noqa: E402
from models import CURATED, challenger_by_id, files_for, is_installed  # noqa: E402
from modes import MODE_META, MODES, ModeChoice, clamp_choice, challengers_for, languages_for, step, supports
from preferences import load_preferences, save_preferences  # noqa: E402
from sentences import LEVEL_IDS, _canonical_level, available_languages, level_label, translation_languages, unlock_threshold  # noqa: E402
from storage import get_level_progress  # noqa: E402

SLIDE_MS = 180


class SideSwitcher(Gtk.Box):
    def __init__(self, caption: str, field: str, on_step) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                         accessible_role=Gtk.AccessibleRole.GROUP)
        self.field = field
        self._base_caption = caption
        self.label = TypeLabel(caption, role="label")
        self.append(self.label)
        # Arrow buttons live inside the inset well, with the well's own padding
        # plus extra margin between the arrows and the centred value.
        self.well = Inset(padding="list", spacing=8, orientation=Gtk.Orientation.HORIZONTAL)
        # Circle shape for arrow buttons as requested — LumaUI icon-only buttons are
        # normally rounded squares (row: 9px radius); adding 999px makes them fully circular.
        self.previous = IconOnlyButton("chevron-left", f"Previous {caption}",
                                       size="row", raised=True, on_click=lambda: on_step(field, -1))
        self.previous.set_halign(Gtk.Align.START)
        self.previous.add_css_class("spitch-circle")
        self.next = IconOnlyButton("chevron-right", f"Next {caption}",
                                   size="row", raised=True, on_click=lambda: on_step(field, 1))
        self.next.set_halign(Gtk.Align.END)
        self.next.add_css_class("spitch-circle")
        self.stack = Gtk.Stack()
        # No fixed min width — dialog uses only max-width. Hexand lets it share space.
        self.stack.set_size_request(-1, -1)
        self.stack.set_hexpand(True)
        self.stack.set_halign(Gtk.Align.CENTER)
        self.stack.set_hhomogeneous(True)
        self.stack.set_vhomogeneous(True)
        # Padding between box edge and content: margin_start/end on value_box.
        value_box = Gtk.Box(halign=Gtk.Align.CENTER, hexpand=True, margin_start=16, margin_end=16)
        self.labels = {
            "first": TypeLabel("", role="title-2", wrap=True),
            "second": TypeLabel("", role="title-2", wrap=True),
        }
        for name, widget in self.labels.items():
            widget.set_halign(Gtk.Align.CENTER)
            widget.label.set_xalign(0.5)
            widget.label.set_max_width_chars(24)
            widget.label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            self.stack.add_named(widget, name)
        self.stack.set_parent(value_box)
        self.visible_name = "first"
        self.well.append(self.previous)
        self.well.append(value_box)
        self.well.append(self.next)
        self.append(self.well)

    def set_caption(self, text: str) -> None:
        self.label.set_text(text)

    def reset_caption(self) -> None:
        self.label.set_text(self._base_caption)

    def set_bounds(self, count: int) -> None:
        enabled = count > 1
        self.previous.set_sensitive(enabled)
        self.next.set_sensitive(enabled)

    def show(self, text: str, direction: int = 0) -> None:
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
    # Max-width only: no forced min. Clamp caps at this, but window can be narrower.
    MAX_WIDTH = MESSAGE_BUBBLE["max_width"] - 120

    def __init__(self, on_start) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.on_start = on_start
        self.prefs = load_preferences()
        self.available = available_languages()
        self.translated = translation_languages()
        self.choice = self._from_prefs()
        self._active_level = self._level_from_prefs()
        self.handle = None
        self._where = None
        self._flow = None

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
                ("level", "Level"),
                ("challenger", "Challenger"),
            )
        }
        for field in ("language_a", "language_b", "level", "challenger"):
            self.append(self.switchers[field])

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, halign=Gtk.Align.END)
        actions.append(Button("Cancel", variant="plain", on_click=self._cancel))
        self.primary = Button("Start", variant="key", icon="play", on_click=self._start)
        actions.append(self.primary)
        self.append(actions)

        # Wrap this box in a Clamp for max-width only.
        self._clamp = Adw.Clamp(maximum_size=self.MAX_WIDTH, tightening_threshold=self.MAX_WIDTH)
        self._clamp.set_child(self)
        self.card = Card(self._clamp, padded=True)
        self.card.add_css_class("lumaui-dialog")
        # No min width request — max-width is handled by Adw.Clamp.

        self._sync()

    def _level_from_prefs(self) -> str:
        mode = getattr(self.choice, "mode", "echo")
        lang_a = getattr(self.choice, "language_a", "en")
        key = f"{lang_a}:{mode}"
        prefs = self.prefs
        active = prefs.active_levels.get(key)
        if active:
            canon = _canonical_level(active)
            if canon in LEVEL_IDS:
                return canon
        unlocked = prefs.unlocked.get(key) or ["level-1"]
        canon_unlocked = [c for c in (_canonical_level(x) for x in unlocked) if c in LEVEL_IDS]
        if canon_unlocked:
            return canon_unlocked[-1]
        return LEVEL_IDS[0]

    def _unlocked_levels(self) -> list[str]:
        lang_a = getattr(self.choice, "language_a", "en")
        mode = getattr(self.choice, "mode", "echo")
        key = f"{lang_a}:{mode}"
        prefs_unlocked = self.prefs.unlocked.get(key) or ["level-1"]
        canon = [c for c in (_canonical_level(x) for x in prefs_unlocked) if c in LEVEL_IDS]
        if not canon:
            canon = ["level-1"]
        try:
            thr = unlock_threshold(lang_a)
        except Exception:
            thr = 20
        chain = list(LEVEL_IDS)
        result = []
        for idx, lvl in enumerate(chain):
            if idx == 0:
                result.append(lvl)
            else:
                prev = chain[idx - 1]
                if _canonical_level(prev) in canon or get_level_progress(lang_a, prev) >= thr:
                    if lvl not in result:
                        if prev in canon or get_level_progress(lang_a, prev) >= thr or prev in result:
                            result.append(lvl)
                        else:
                            break
                else:
                    if prev in result and get_level_progress(lang_a, prev) >= thr:
                        result.append(lvl)
                    else:
                        break
        for lvl in canon:
            if lvl not in result:
                result.append(lvl)
        seen = []
        for lvl in LEVEL_IDS:
            if lvl in result and lvl not in seen:
                seen.append(lvl)
        return seen if seen else ["level-1"]

    def _from_prefs(self) -> ModeChoice:
        return clamp_choice(
            ModeChoice(mode=self.prefs.mode, language_a=self.prefs.language_a,
                       language_b=self.prefs.language_b, challenger=self.prefs.challenger,
                       byo_language=self.prefs.byo_language),
            self.available, translated=self.translated, installed=self._installed(),
        )

    def _installed(self) -> tuple[str, ...]:
        ids = [item.id for item in CURATED if is_installed(item.repo, files_for(item))]
        if self.prefs.byo_repo and self.prefs.byo_files and is_installed(self.prefs.byo_repo, self.prefs.byo_files):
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
            if installed:
                return tuple(code for code in self.translated
                             if code != self.choice.language_a
                             and any(supports(cid, code, self.prefs.byo_language) for cid in installed))
            else:
                return tuple(code for code in self.translated if code != self.choice.language_a)
        if field == "level":
            return tuple(self._unlocked_levels())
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
        if field == "level":
            canon = _canonical_level(value)
            try:
                return level_label("en", canon)
            except Exception:
                return canon
        if field in ("language_a", "language_b"):
            try:
                from sentences import language_name as _lname
                return _lname(value)
            except ValueError:
                return value
        item = challenger_by_id(value)
        if item is not None:
            return item.name
        return prefs.byo_repo or "Your challenger" if value == CUSTOM else value

    def _mode_changed(self, key: str) -> None:
        self.choice = clamp_choice(replace(self.choice, mode=key), self.available,
                                   translated=self.translated, installed=self._installed())
        if self.modes.current != key:
            self.modes.set_current(key)
        self._active_level = self._level_from_prefs()
        self._sync()

    def _step(self, field: str, direction: int) -> None:
        if field == "level":
            allowed = self._allowed("level")
            if not allowed:
                return
            try:
                idx = allowed.index(self._active_level)
            except ValueError:
                idx = 0
            idx = (idx + direction) % len(allowed)
            self._active_level = allowed[idx]
            self.switchers[field].show(self._display(field, self._active_level, self.prefs), direction)
            self._sync(skip=field)
            return

        self.choice = step(self.choice, field, direction, self.available,
                           translated=self.translated, installed=self._installed(),
                           include_byo=self._include_byo(), byo_language=self.prefs.byo_language)
        self.switchers[field].show(self._display(field, getattr(self.choice, field), self.prefs), direction)
        if field in ("language_a", "mode"):
            self._active_level = self._level_from_prefs()
        self._sync(skip=field)

    def _set_primary_icon(self, name: str) -> None:
        try:
            from luma_appkit import icons as _icons
            child = self.primary.get_child()
            if isinstance(child, Gtk.Box):
                first = child.get_first_child()
                if first is not None:
                    child.remove(first)
                    child.prepend(_icons.image(name))
            else:
                # Fallback: recreate content box with icon+label
                cur = self.primary.label_widget.get_label() if hasattr(self.primary, 'label_widget') else "Start"
                box = Gtk.Box(halign=Gtk.Align.CENTER)
                box.append(_icons.image(name))
                box.append(Gtk.Label(label=cur))
                self.primary.set_child(box)
        except Exception:
            pass

    def _sync(self, skip: str | None = None) -> None:
        self.description.set_text(MODE_META[self.choice.mode]["description"])
        # Echo and Mismatch only have one language field visible → label it "Language"
        if self.choice.mode in ("echo", "mismatch"):
            self.switchers["language_a"].set_caption("Language")
        else:
            self.switchers["language_a"].set_caption("Language A")
        self.switchers["language_b"].reset_caption()
        self.switchers["level"].reset_caption()
        self.switchers["challenger"].reset_caption()
        self.switchers["language_b"].set_visible(self.choice.mode == "translate")
        for field, switcher in self.switchers.items():
            if field != "mode":
                switcher.set_bounds(len(self._allowed(field)))
        needed = self._challenger_files(self.choice.challenger)
        installed = needed and is_installed(self._repo(self.choice.challenger), needed)
        self.primary.set_label_text("Start" if installed else "Download")
        self._set_primary_icon("play" if installed else "download")
        for field, switcher in self.switchers.items():
            if field == skip:
                continue
            if field == "level":
                value = self._active_level
            else:
                value = getattr(self.choice, field)
            text = self._display(field, value, self.prefs)
            if switcher.current() != text:
                switcher.show(text)

    @staticmethod
    def _reenable_targets(widget: Gtk.Widget) -> None:
        """After LayerHost sets can_target False on close, mouse stops working while keyboard still does."""
        try:
            widget.set_can_target(True)
            # set_can_focus is not needed for every child, but for the card and mode switch
            widget.set_can_focus(True)
        except Exception:
            pass
        child = widget.get_first_child()
        while child is not None:
            StartGate._reenable_targets(child)
            child = child.get_next_sibling()

    def present(self, where: Gtk.Widget, *, demo_mode: str | None = None) -> None:
        self._where = where
        # If a previous modal was closed via outside tap (mobile drawer) or
        # nudge (desktop), LayerHost removes it after a fade and sets
        # can_target False on the card subtree. Re-presenting must undo that,
        # otherwise clicking Start again does nothing until app restart.
        if self.handle is not None:
            if not getattr(self.handle, 'closed', True):
                try:
                    self.handle.close(quiet=True)
                except Exception:
                    pass
            self.handle = None
        for root in (self.card, self._clamp, self):
            try:
                if root is not None:
                    StartGate._reenable_targets(root)
            except Exception:
                pass
        self.prefs = load_preferences()
        self.choice = self._from_prefs()
        self._active_level = self._level_from_prefs()
        if demo_mode in MODES:
            self.choice = clamp_choice(replace(self.choice, mode=demo_mode),
                                       self.available, translated=self.translated,
                                       installed=self._installed())
            self._active_level = self._level_from_prefs()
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
        self.handle = None

    def _cancel(self, _button=None) -> None:
        handle, self.handle = self.handle, None
        if handle is not None:
            handle.cancel()

    def _start(self, _button=None) -> None:
        needed = self._challenger_files(self.choice.challenger)
        if not needed or not is_installed(self._repo(self.choice.challenger), needed):
            from challenger import ChallengerFlow
            self._close()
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
        GLib.idle_add(self._reopen_after_download)

    def _reopen_after_download(self) -> bool:
        self._flow = None
        if self._where is not None:
            self.present(self._where)
        return False

    def _commit(self) -> None:
        prefs = load_preferences()
        prefs.mode = self.choice.mode
        prefs.language_a = self.choice.language_a
        prefs.language_b = self.choice.language_b
        prefs.challenger = self.choice.challenger
        prefs.byo_language = self.prefs.byo_language
        key = f"{prefs.language_a}:{prefs.mode}"
        prefs.active_levels[key] = self._active_level
        unlocked = prefs.unlocked.get(key) or ["level-1"]
        if self._active_level not in [_canonical_level(x) for x in unlocked]:
            unlocked.append(self._active_level)
            prefs.unlocked[key] = unlocked
        save_preferences(prefs)
        self._close()
        self.on_start(self.choice)
