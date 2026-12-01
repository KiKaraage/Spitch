#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Records: rounds with language-grouped best totals and mode tabs.

- Best total — grouped per language (and language pair for mismatch/translate) × level, per mode.
- Mode tabs: ModeSwitch when ≥2 modes present; hidden when no results (EmptyState).
- Rounds list: padded rows, unfinished marker after timestamp, retry-deduped.
- Narrow width: "/ 500" hidden via CSS breakpoint class in main.py (not via notify::width loop).
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import Card, EmptyState, Inset, ModeSwitch, PageHeader, TypeLabel, lumaui_icon

from sentences import LEVEL_IDS, _canonical_level, language_name, level_label
from storage import available_modes, best_total_by_mode_language_level, load_rounds, local_when
from ui import CONTENT_MAX_WIDTH, PAGE_INSET, Page, centre_back_glyph, title

MODE_LABELS = {"all": "All", "echo": "Echo", "mismatch": "Mismatch", "translate": "Translate"}
MODE_ORDER = ["echo", "mismatch", "translate"]  # data order, "all" is UI-only


def _fmt_lang_key_display(lang_key: str) -> str:
    if "->" in lang_key:
        a, b = lang_key.split("->", 1)
        try:
            return f"{language_name(a)} → {language_name(b)}"
        except Exception:
            return lang_key.replace("->", " → ")
    try:
        return language_name(lang_key)
    except Exception:
        return lang_key


def _fmt_rounds_lang(rnd: dict) -> str:
    lang_a = rnd.get("language", "en")
    lang_b = rnd.get("language_b", "")

    def name(code: str) -> str:
        try:
            return language_name(code)
        except Exception:
            return code

    if lang_b:
        return f"{name(lang_a)} → {name(lang_b)}"
    return name(lang_a)


class AttemptsView(Page):
    def __init__(self, trail, start) -> None:
        super().__init__()
        self.start = start
        self.trail = trail
        self._selected_mode = "all"
        self._grouped: dict = {}
        self._all_grouped: dict[tuple[str, str], int] = {}
        self._modes_present: list[str] = []

        header = PageHeader(trail)
        centre_back_glyph(header)
        self.append(header)

        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.content.set_margin_top(PAGE_INSET)
        self.content.set_margin_bottom(PAGE_INSET)
        self.content.set_margin_start(PAGE_INSET)
        self.content.set_margin_end(PAGE_INSET)
        self.clamp = Adw.Clamp(maximum_size=CONTENT_MAX_WIDTH,
                               tightening_threshold=CONTENT_MAX_WIDTH)
        self.clamp.set_child(self.content)
        scroll.set_child(self.clamp)
        self.append(scroll)

        self.refresh()

    def refresh(self) -> None:
        for child in list(self.content):
            self.content.remove(child)

        rounds = load_rounds()
        if not rounds:
            self.content.append(EmptyState(
                "No rounds yet", "Play a round to start your record.",
                lumaui_icon("history"), primary=("Start game", self.start),
            ))
            self._grouped = {}
            self._modes_present = []
            return

        modes_present = [m for m in MODE_ORDER if m in set(r.get("mode", "echo") for r in rounds)]
        if not modes_present:
            modes_present = available_modes() or ["echo"]
        self._modes_present = modes_present

        # Build best totals always – needed for "All"
        self._grouped = best_total_by_mode_language_level()
        # Precompute All = max across modes per lang×level
        all_best: dict[tuple[str, str], int] = {}
        for mode_data in self._grouped.values():
            for key, total in mode_data.items():
                all_best[key] = max(all_best.get(key, 0), total)
        self._all_grouped = all_best

        # Tab bar: always "All" + whichever modes have data; hidden only when no results (returned above).
        # If only 1 real mode present, we still show All + that mode = 2 tabs.
        tab_modes = ["all"] + modes_present
        # Default selection: All
        if self._selected_mode not in tab_modes:
            self._selected_mode = "all"

        labels = [(mid, MODE_LABELS.get(mid, mid)) for mid in tab_modes]
        try:
            switch = ModeSwitch(labels, current=self._selected_mode,
                                labels_only=True, on_change=self._on_mode_change)
            self.content.append(switch)
        except Exception:
            pass

        self._best_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.content.append(self._best_container)

        self.content.append(title("Rounds"))
        self._rounds_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.content.append(self._rounds_container)

        self._rebuild_best()
        self._rebuild_rounds()

    def _on_mode_change(self, mode: str) -> None:
        self._selected_mode = mode
        self._rebuild_best()
        self._rebuild_rounds()

    def _rebuild_best(self):
        if not hasattr(self, "_best_container"):
            return
        for c in list(self._best_container):
            self._best_container.remove(c)

        mode = self._selected_mode
        if mode == "all":
            data = self._all_grouped
        else:
            data = self._grouped.get(mode, {}) if self._grouped else {}
        by_lang: dict[str, dict[str, int]] = {}
        for (lang_key, level), total in data.items():
            by_lang.setdefault(lang_key, {})[level] = total

        for lang_key in sorted(by_lang.keys(), key=lambda k: _fmt_lang_key_display(k).lower()):
            level_map = by_lang[lang_key]
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            box.append(title(f"Best total — {_fmt_lang_key_display(lang_key)}"))
            order = {lvl: i for i, lvl in enumerate(LEVEL_IDS)}
            for lvl in sorted(level_map.keys(), key=lambda k: (order.get(_canonical_level(k), 999), k)):
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                lab = TypeLabel(level_label("en", lvl), role="body")
                lab.set_hexpand(True)
                val = TypeLabel(f"{level_map[lvl]}", role="title-2")
                val.set_halign(Gtk.Align.END)
                row.append(lab)
                row.append(val)
                box.append(row)
            card = Card(box)
            self._best_container.append(card)

    def _rebuild_rounds(self):
        if not hasattr(self, "_rounds_container"):
            return
        for c in list(self._rounds_container):
            self._rounds_container.remove(c)

        rounds_all = load_rounds()
        if self._selected_mode == "all":
            filtered = rounds_all
        else:
            filtered = [r for r in rounds_all if r.get("mode", "echo") == self._selected_mode]
        if not filtered:
            self._rounds_container.append(
                TypeLabel(f"No rounds for {MODE_LABELS.get(self._selected_mode, self._selected_mode)} yet.", role="body"))
            return

        rows = Inset(padding="list")
        for rnd in reversed(filtered):
            rows.append(self._round_row(rnd))
        self._rounds_container.append(rows)

    @staticmethod
    def _round_row(rnd: dict) -> Gtk.Widget:
        level = rnd.get("level", LEVEL_IDS[0])
        canon_level = _canonical_level(level)
        mode = MODE_LABELS.get(rnd.get("mode", "echo"), rnd.get("mode", "echo"))
        total = int(rnd.get("total", 0))
        count = rnd.get("count", 5)
        scores = rnd.get("scores", [])
        lang_str = _fmt_rounds_lang(rnd)

        top_text = f"{mode} · {level_label('en', canon_level)} · {lang_str}"
        if rnd.get("model"):
            top_text += f" · {rnd.get('model')}"

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        left = TypeLabel(top_text, role="label", wrap=True)
        left.set_hexpand(True)

        # "/ 500" removed – show only number
        total_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        total_box.set_halign(Gtk.Align.END)
        num = TypeLabel(str(total), role="title-2")
        total_box.append(num)

        top.append(left)
        top.append(total_box)

        mid = None
        if scores:
            mid = TypeLabel(" · ".join(str(s) for s in scores), role="body", wrap=True)
            mid.set_hexpand(True)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ts_raw = rnd.get("ts", "")
        base_ts = local_when(ts_raw) if ts_raw else ""
        if count < 5:
            base_ts = f"{base_ts} · Unfinished" if base_ts else "Unfinished"
        stamp = TypeLabel(base_ts, role="caption")
        stamp.set_hexpand(True)
        suffix_lbl = TypeLabel(f"{count} sentences", role="caption")
        bottom.append(stamp)
        bottom.append(suffix_lbl)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(10)
        box.set_margin_bottom(10)
        box.set_margin_start(12)
        box.set_margin_end(12)
        box.append(top)
        if mid is not None:
            box.append(mid)
        box.append(bottom)
        return box
