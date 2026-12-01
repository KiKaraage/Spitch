#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Home: today's goal, a glance row, and a table of the last five games."""

from __future__ import annotations

from datetime import date, datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    CountBadge,
    EmptyState,
    ProgressLine,
    StatusPill,
    TypeLabel,
    lumaui_icon,
)

from challenger import ChallengerFlow  # noqa: E402
from sentences import _canonical_level, level_label
from storage import load_rounds, load_scores, local_when, streak_days, weekly_average
from ui import DAILY_GOAL, HOME_GAP, HOME_MAX_WIDTH, PAGE_MARGIN, Page, title


def when(timestamp: str) -> str:
    """Local time, from UTC ISO ts."""
    return local_when(timestamp)


def played_today(scores: list[dict]) -> int:
    today = date.today()
    count = 0
    for score in scores:
        try:
            if datetime.fromisoformat(score["ts"]).date() == today:
                count += 1
        except (KeyError, ValueError):
            continue
    return count


def _stat_card(label: str, value: str) -> Card:
    """A Luma stat well for the glance row."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.append(TypeLabel(label, role="label"))
    box.append(TypeLabel(value, role="numeric"))
    card = Card(box, shape="stat")
    card.set_hexpand(True)
    return card


class HomeView(Page):
    """The final Home: daily goal, last round / best, and the last five games."""

    def __init__(self, start, host, open_records) -> None:
        super().__init__()
        self.start = start
        self.host = host
        self.open_records_cb = open_records
        self.flow = ChallengerFlow(
            host,
            on_discard=lambda: None,
            on_installed=lambda: None,
            on_continue=self._close_flow,
        )

        # The scroll viewport clips at its own edges. A Luma Card draws its
        # 1px ring and drop shadow *outside* its box, so a card flush with the
        # viewport loses them on the left and looks cut off. Keep the page's
        # side inset inside the scrolled content instead: the cards keep the
        # same place on screen, but now have room for their left edge.
        self.set_margin_start(0)
        self.set_margin_end(0)
        # The page has no outer bottom padding: the scroller goes to the island
        # edge. The gap under the header is split: a small part stays on the
        # header so it does not scroll away, the rest insets the scrolled
        # content so the first card is not flush with the scroller's top.
        self.set_margin_bottom(0)
        self.set_spacing(0)

        # The title is the page header, so it sits outside the scroller
        # and stays put while the rest of Home moves under it.
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.set_margin_start(PAGE_MARGIN)
        head.set_margin_end(PAGE_MARGIN)
        head.set_margin_bottom(HOME_GAP)
        heading = TypeLabel("Let's play today!", role="title-1")
        heading.set_hexpand(True)
        head.append(heading)
        # The header stays outside the scroller, but it must stop growing at
        # the same width as the content below it, so their edges line up. A
        # plain maximum works on every screen: below 720 it has no effect, so
        # a phone keeps the full width.
        self.head_clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,
                                    tightening_threshold=HOME_MAX_WIDTH)
        self.head_clamp.set_child(head)
        self.append(self.head_clamp)

        # This page is taller than a phone screen, so it scrolls inside the
        # island — Luma's own pages put their content in a ScrolledWindow. The
        # insets live inside the viewport: cards need room for their outside
        # ring/shadow, the first card is not flush with the top, and the last
        # card must not be cut off.
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(HOME_GAP)
        content.set_margin_bottom(PAGE_MARGIN)
        content.set_margin_start(PAGE_MARGIN)
        content.set_margin_end(PAGE_MARGIN)
        # This clamp stops a wide Home from stretching its table across a
        # tablet or desktop. The maximum is unconditional: a phone is already
        # narrower than 720, so it keeps every pixel, while a wide window gets
        # the same readable cap as the header.
        self.clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,
                               tightening_threshold=HOME_MAX_WIDTH)
        self.clamp.set_child(content)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.clamp)
        self.append(scroll)

        # Daily goal, first in the scrolling content.
        goal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.goal_count = TypeLabel("0 of 3 rounds", role="lead")
        goal.append(self.goal_count)
        self.goal_progress = ProgressLine(0, size="hero", label="Daily practice")
        goal.append(self.goal_progress)
        goal.append(Button("Start game", variant="key", icon="play", on_click=start))
        content.append(Card(goal))

        # Last round and personal best, read from the saved scores.
        self.glance = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        content.append(self.glance)

        # Streak and weekly trend sit beside the glance row, not in a chart.
        self.progress_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        content.append(self.progress_row)

        # The last five games as a horizontal table: Level, Score, Date & Time.
        games_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        games_head.append(title("Last 5 games"))
        self.streak_pill = StatusPill("not-on-luma", "Start a streak")
        games_head.append(self.streak_pill)
        content.append(games_head)
        self.history = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.append(Card(self.history))

        # Bottom row: sessions and challenger management. On a narrow phone
        # the labels clip when kept side by side, so the row stacks vertically
        # (see the breakpoint in main.py). The count is a badge *inside* the
        # Show-sessions button: icon + label + pill, all one control.
        self.bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.sessions_button = Button(
            "Show sessions", variant="plain", icon="history",
            on_click=open_records,
        )
        self.attempt_badge = CountBadge(0)
        # Button with an icon has a Box child (lumaui-text-button-content);
        # append the badge inside so icon + label + pill are one control.
        inner = self.sessions_button.get_child()
        assert isinstance(inner, Gtk.Box)
        inner.append(self.attempt_badge)
        self.bottom.append(self.sessions_button)
        self._bottom_spacer = Gtk.Box(hexpand=True)
        self.bottom.append(self._bottom_spacer)
        self.manage_button = Button(
            "Manage your challengers", variant="plain", icon="sparkles",
            on_click=self._open_challengers,
        )
        self.bottom.append(self.manage_button)
        content.append(self.bottom)
        self.refresh()

    def refresh(self) -> None:
        """Rebuild glance, goal and last-5 rounds from stored rounds."""
        scores = load_scores()
        rounds = load_rounds()
        MODE_LABELS = {"echo": "Echo", "mismatch": "Mismatch", "translate": "Translate"}

        for child in list(self.glance):
            self.glance.remove(child)
        last_total = rounds[-1]["total"] if rounds else 0
        best_total = max((r["total"] for r in rounds), default=0)
        self.glance.append(_stat_card("Last round", f"{last_total} / 500"))
        self.glance.append(_stat_card("Personal best", f"{best_total} / 500"))

        for child in list(self.progress_row):
            self.progress_row.remove(child)
        streak = streak_days(scores)
        self.progress_row.append(_stat_card("Day streak", str(streak)))
        self.progress_row.append(_stat_card("7-day avg", str(weekly_average(scores))))
        self.streak_pill.set_kind(
            "on-luma" if streak else "not-on-luma",
            f"{streak}-day streak" if streak else "Start a streak",
        )
        self.attempt_badge.set_count(len(rounds))

        # Daily goal counts rounds, not individual sentences
        played = 0
        today = date.today()
        for rnd in rounds:
            try:
                if datetime.fromisoformat(rnd["ts"]).date() == today:
                    played += 1
            except Exception:
                continue
        played = min(played, DAILY_GOAL)
        self.goal_count.set_text(f"{played} of {DAILY_GOAL} rounds")
        self.goal_progress.set_fraction(played / DAILY_GOAL)

        for child in list(self.history):
            self.history.remove(child)
        if not rounds:
            self.history.append(EmptyState(
                "No games yet",
                "Your last five rounds will show here.",
                lumaui_icon("history"),
                primary=("Start game", self.start),
            ))
            return

        recent = rounds[-5:]
        table = Gtk.Grid(column_spacing=16, row_spacing=8)
        table.set_column_homogeneous(True)
        for column, label in enumerate(("Level", "Total", "Date & Time")):
            cell = TypeLabel(label, role="label")
            cell.set_halign(Gtk.Align.START)
            table.attach(cell, column, 0, 1, 1)
        for row, rnd in enumerate(recent, start=1):
            lvl = _canonical_level(rnd.get("level", "level-1"))
            mode = MODE_LABELS.get(rnd.get("mode", "echo"), rnd.get("mode", "echo"))
            level = TypeLabel(f"{mode} · {level_label('en', lvl)}", role="body")
            level.set_halign(Gtk.Align.START)
            table.attach(level, 0, row, 1, 1)
            score = TypeLabel(f"{rnd.get('total', 0)} / 500", role="title-2")
            score.set_halign(Gtk.Align.START)
            table.attach(score, 1, row, 1, 1)
            stamp = TypeLabel(when(rnd.get("ts", "")), role="caption")
            stamp.set_halign(Gtk.Align.START)
            table.attach(stamp, 2, row, 1, 1)
        self.history.append(table)

    def _open_challengers(self, _button=None) -> None:
        self.flow.present(self.manage_button)

    def _close_flow(self, _button=None) -> None:
        self.flow.close()

    def show_demo(self, state: str) -> None:
        if state == "challenger":
            self._open_challengers()
