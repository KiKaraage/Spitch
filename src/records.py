#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Records: per-round rows — Mode (Echo/Mismatch/Translate), Languages (A or A→B),
Level (Level 1..5), Total (0-500). Sentence text is stored but hidden in UI.
Score list (5 sub-scores) shown without sentence text.
"""

from __future__ import annotations

from datetime import datetime, timezone

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import Card, EmptyState, Inset, PageHeader, TypeLabel, lumaui_icon

from sentences import LEVEL_IDS, _canonical_level, level_label
from storage import best_total_by_level, load_rounds, local_when
from ui import CONTENT_MAX_WIDTH, PAGE_INSET, Page, centre_back_glyph, title

MODE_LABELS = {"echo": "Echo", "mismatch": "Mismatch", "translate": "Translate"}


def _fmt_lang_pair(rnd: dict) -> str:
    """Echo: 1 lang; Mismatch/Translate: 2 langs (A → B or A + challenger lang)."""
    mode = rnd.get("mode", "echo")
    lang_a = rnd.get("language", "en")
    lang_b = rnd.get("language_b", "")
    langs = rnd.get("languages", (lang_a,))
    # language_name lookup — fallback to code
    def name(code: str) -> str:
        try:
            from sentences import language_name
            return language_name(code)
        except Exception:
            return code
    if mode == "echo":
        return name(lang_a)
    if mode == "mismatch":
        # Mismatch: played language A (non-supported) — show A → B? Actually challenger doesn't support A.
        # Show A with challenger model? But spec says 2 langs for mismatch+translate.
        # For mismatch we show A → challenger-target? Keep language_b if stored.
        if lang_b:
            return f"{name(lang_a)} → {name(lang_b)}"
        # else just A (but still mention as A)
        return name(lang_a)
    if mode == "translate":
        # Translate: A (shown) → B (target spoken)
        if lang_b:
            return f"{name(lang_a)} → {name(lang_b)}"
        return name(lang_a)
    # fallback
    if len(langs) >= 2 and langs[1]:
        return f"{name(langs[0])} → {name(langs[1])}"
    return name(langs[0]) if langs else ""


class AttemptsView(Page):
    def __init__(self, trail, start) -> None:
        super().__init__()
        self.start = start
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
                "No rounds yet",
                "Play a round to start your record.",
                lumaui_icon("history"),
                primary=("Start game", self.start),
            ))
            return

        bests = best_total_by_level()
        best_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        best_box.append(title("Best total by level"))
        order = {level: index for index, level in enumerate(LEVEL_IDS)}
        for level in sorted(bests, key=lambda key: (order.get(_canonical_level(key), len(order)), key)):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = TypeLabel(level_label("en", level), role="body")
            label.set_hexpand(True)
            value = TypeLabel(f"{bests[level]} / 500", role="title-2")
            value.set_halign(Gtk.Align.END)
            row.append(label)
            row.append(value)
            best_box.append(row)
        self.content.append(Card(best_box))

        self.content.append(title("Rounds"))
        rows = Inset(padding="list")
        for rnd in reversed(rounds):
            rows.append(self._round_row(rnd))
        self.content.append(rows)

    @staticmethod
    def _round_row(rnd: dict) -> Gtk.Widget:
        level = rnd.get("level", LEVEL_IDS[0])
        canon_level = _canonical_level(level)
        mode = MODE_LABELS.get(rnd.get("mode", "echo"), rnd.get("mode", "echo"))
        total = rnd.get("total", 0)
        count = rnd.get("count", 5)
        scores = rnd.get("scores", [])
        lang_str = _fmt_lang_pair(rnd)

        # Top: Mode · Level · Language(s) · Model
        top_text = f"{mode} · {level_label('en', canon_level)} · {lang_str}"
        if rnd.get("model"):
            top_text += f" · {rnd.get('model')}"
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        left = TypeLabel(top_text, role="label")
        left.set_hexpand(True)
        right = TypeLabel(f"{total} / 500", role="title-2")
        top.append(left)
        top.append(right)

        mid = None
        if scores:
            mid = TypeLabel(" · ".join(str(s) for s in scores), role="body")
            mid.set_hexpand(True)

        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        ts_raw = rnd.get("ts", "")
        stamp = TypeLabel(local_when(ts_raw) if ts_raw else "", role="caption")
        stamp.set_hexpand(True)
        suffix = TypeLabel(f"{count} sentences", role="caption")
        bottom.append(stamp)
        bottom.append(suffix)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.append(top)
        if mid is not None:
            box.append(mid)
        box.append(bottom)
        return box
