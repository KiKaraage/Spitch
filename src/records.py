#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Records: every saved attempt and the best reached at each level."""

from __future__ import annotations

from datetime import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Card,
    EmptyState,
    Inset,
    PageHeader,
    TypeLabel,
    lumaui_icon,
)

from sentences import LEVEL_IDS, level_label
from storage import best_by_level, load_scores
from ui import CONTENT_MAX_WIDTH, PAGE_INSET, Page, centre_back_glyph, title


def when(timestamp: str) -> str:
    """An ISO score timestamp as a short, plain date and time."""
    try:
        return datetime.fromisoformat(timestamp).strftime("%d %b, %H:%M")
    except (ValueError, TypeError):
        return timestamp


class AttemptsView(Page):
    """The full history, reached from Home through the navigation trail."""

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
        # Like Settings, the full history must stop growing on a tablet or
        # desktop. Without a clamp it stretches to the whole window at wide
        # sizes, which makes a single line of heard text unreadably long.
        self.clamp = Adw.Clamp(maximum_size=CONTENT_MAX_WIDTH,
                               tightening_threshold=CONTENT_MAX_WIDTH)
        self.clamp.set_child(self.content)
        scroll.set_child(self.clamp)
        self.append(scroll)
        self.refresh()

    def refresh(self) -> None:
        """Rebuild the bests and the full list from the saved attempts."""
        for child in list(self.content):
            self.content.remove(child)
        scores = load_scores()
        if not scores:
            self.content.append(EmptyState(
                "No attempts yet",
                "Play a round to start your record.",
                lumaui_icon("history"),
                primary=("Start game", self.start),
            ))
            return

        bests = best_by_level(scores)
        best_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        best_box.append(title("Best by level"))
        order = {level: index for index, level in enumerate(LEVEL_IDS)}
        for level in sorted(bests, key=lambda key: (order.get(key, len(order)), key)):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            label = TypeLabel(level_label("en", level), role="body")
            label.set_hexpand(True)
            value = TypeLabel(str(bests[level]), role="title-2")
            value.set_halign(Gtk.Align.END)
            row.append(label)
            row.append(value)
            best_box.append(row)
        self.content.append(Card(best_box))

        self.content.append(title("All attempts"))
        rows = Inset(padding="list")
        for item in reversed(scores):
            level = item.get("level") or item.get("length") or "basic"
            rows.append(self._attempt_row(level, item))
        self.content.append(rows)

    @staticmethod
    def _attempt_row(level: str, item: dict) -> Gtk.Widget:
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        label = TypeLabel(f"{level_label('en', level)} · {item.get('model', '')}", role="label")
        label.set_hexpand(True)
        score = TypeLabel(str(item.get("score", 0)), role="title-2")
        top.append(label)
        top.append(score)
        heard = TypeLabel(f"Heard: {item.get('heard') or '(nothing)'}", role="body", wrap=True)
        heard.set_hexpand(True)
        bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        stamp = TypeLabel(when(item.get("ts", "")), role="caption")
        stamp.set_hexpand(True)
        bottom.append(stamp)
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        row.append(top)
        row.append(heard)
        row.append(bottom)
        return row
