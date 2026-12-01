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
    return local_when(timestamp)


def _stat_card(label: str, value: str) -> Card:
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.append(TypeLabel(label, role="label"))
    box.append(TypeLabel(value, role="numeric"))
    card = Card(box, shape="stat")
    card.set_hexpand(True)
    return card


class HomeView(Page):
    def __init__(self, start, host, open_records) -> None:
        super().__init__()
        self.start = start
        self.host = host
        self.open_records_cb = open_records
        self.flow = ChallengerFlow(
            host, on_discard=lambda: None, on_installed=lambda: None, on_continue=self._close_flow,
        )
        self.set_margin_start(0)
        self.set_margin_end(0)
        self.set_margin_bottom(0)
        self.set_spacing(0)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.set_margin_start(PAGE_MARGIN)
        head.set_margin_end(PAGE_MARGIN)
        head.set_margin_bottom(HOME_GAP)
        heading = TypeLabel("Let's play", role="title-1")
        heading.set_hexpand(True)
        head.append(heading)
        self.head_clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,
                                    tightening_threshold=HOME_MAX_WIDTH)
        self.head_clamp.set_child(head)
        self.append(self.head_clamp)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(HOME_GAP)
        content.set_margin_bottom(PAGE_MARGIN)
        content.set_margin_start(PAGE_MARGIN)
        content.set_margin_end(PAGE_MARGIN)
        self.clamp = Adw.Clamp(maximum_size=HOME_MAX_WIDTH,
                               tightening_threshold=HOME_MAX_WIDTH)
        self.clamp.set_child(content)
        scroll = Gtk.ScrolledWindow(vexpand=True, hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroll.set_child(self.clamp)
        self.append(scroll)

        # Daily goal
        goal = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        goal_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.goal_count = TypeLabel("0 of 3 rounds", role="lead")
        self.goal_count.set_hexpand(True)
        self.goal_hint = TypeLabel("Your daily exercise", role="label")
        self.goal_hint.set_halign(Gtk.Align.END)
        self.goal_hint.set_valign(Gtk.Align.CENTER)
        goal_row.append(self.goal_count)
        goal_row.append(self.goal_hint)
        goal.append(goal_row)
        self.goal_progress = ProgressLine(0, size="hero", label="Daily practice")
        goal.append(self.goal_progress)
        goal.append(Button("Start game", variant="key", icon="play", on_click=start))
        content.append(Card(goal))

        self.glance = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        content.append(self.glance)
        self.progress_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)
        content.append(self.progress_row)

        games_head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        games_head.append(title("Last 5 games"))
        self.streak_pill = StatusPill("not-on-luma", "Start a streak")
        games_head.append(self.streak_pill)
        content.append(games_head)
        self.history = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        content.append(Card(self.history))

        self.bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.sessions_button = Button("Show sessions", variant="plain", icon="history", on_click=open_records)
        self.attempt_badge = CountBadge(0)
        inner = self.sessions_button.get_child()
        assert isinstance(inner, Gtk.Box)
        inner.append(self.attempt_badge)
        self.bottom.append(self.sessions_button)
        self._bottom_spacer = Gtk.Box(hexpand=True)
        self.bottom.append(self._bottom_spacer)
        self.manage_button = Button("Manage your challengers", variant="plain", icon="sparkles", on_click=self._open_challengers)
        self.bottom.append(self.manage_button)
        content.append(self.bottom)

        self.refresh()

    def refresh(self) -> None:
        scores = load_scores()
        rounds = load_rounds()
        MODE_LABELS = {"echo": "Echo", "mismatch": "Mismatch", "translate": "Translate"}

        for child in list(self.glance):
            self.glance.remove(child)
        last_total = rounds[-1]["total"] if rounds else 0
        best_total = max((r["total"] for r in rounds), default=0)
        self.glance.append(_stat_card("Last round", f"{last_total}"))
        self.glance.append(_stat_card("Personal best", f"{best_total}"))

        for child in list(self.progress_row):
            self.progress_row.remove(child)
        streak = streak_days(scores)
        self.progress_row.append(_stat_card("Day streak", str(streak)))
        self.progress_row.append(_stat_card("7-day avg", str(weekly_average(scores))))
        self.streak_pill.set_kind("on-luma" if streak else "not-on-luma",
                                  f"{streak}-day streak" if streak else "Start a streak")
        self.attempt_badge.set_count(len(rounds))

        played = 0
        today = date.today()
        for rnd in rounds:
            try:
                if datetime.fromisoformat(rnd["ts"]).date() == today:
                    played += 1
            except Exception:
                continue
        bar_played = min(played, DAILY_GOAL)
        if played >= DAILY_GOAL:
            label = f"{played} round" if played == 1 else f"{played} rounds"
            self.goal_count.set_text(label)
            self.goal_hint.set_text("Try other challenges")
        else:
            self.goal_count.set_text(f"{played} of {DAILY_GOAL} rounds")
            self.goal_hint.set_text("Your daily exercise")
        self.goal_progress.set_fraction(bar_played / DAILY_GOAL if DAILY_GOAL else 0)

        for child in list(self.history):
            self.history.remove(child)
        if not rounds:
            self.history.append(EmptyState("No games yet", "Your last five rounds will show here.",
                                           lumaui_icon("history"), primary=("Start game", self.start)))
            return

        recent = rounds[-5:]
        # Phone-narrow: 3-column Grid clips "Try other chal" and date. Use vertical list per row on narrow via breakpoint?
        # For now make columns not homogeneous and allow ellipsis on the middle Level label.
        table = Gtk.Grid(column_spacing=12, row_spacing=8)
        table.set_column_homogeneous(False)
        for column, label in enumerate(("Level", "Total", "Date & Time")):
            cell = TypeLabel(label, role="label")
            cell.set_halign(Gtk.Align.START)
            if column == 0:
                cell.set_hexpand(True)
            table.attach(cell, column, 0, 1, 1)

        for row_idx, rnd in enumerate(recent, start=1):
            lvl = _canonical_level(rnd.get("level", "level-1"))
            mode = MODE_LABELS.get(rnd.get("mode", "echo"), rnd.get("mode", "echo"))
            level_lbl = TypeLabel(f"{mode} · {level_label('en', lvl)}", role="body")
            level_lbl.set_halign(Gtk.Align.START)
            level_lbl.set_hexpand(True)
            table.attach(level_lbl, 0, row_idx, 1, 1)

            # Total – just number now
            total_val = int(rnd.get("total", 0))
            score_lbl = TypeLabel(str(total_val), role="title-2")
            score_lbl.set_halign(Gtk.Align.START)
            table.attach(score_lbl, 1, row_idx, 1, 1)

            stamp = TypeLabel(when(rnd.get("ts", "")), role="caption")
            stamp.set_halign(Gtk.Align.END)
            stamp.label.set_ellipsize(3)
            table.attach(stamp, 2, row_idx, 1, 1)

        self.history.append(table)

    def _open_challengers(self, _button=None) -> None:
        self.flow.present(self.manage_button)

    def _close_flow(self, _button=None) -> None:
        self.flow.close()

    def show_demo(self, state: str) -> None:
        if state == "challenger":
            self._open_challengers()
