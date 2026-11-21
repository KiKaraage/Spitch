#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Settings: a model-picker skeleton pushed behind Home through the trail."""

from __future__ import annotations

from luma_appkit import EmptyState, PageHeader, lumaui_icon  # noqa: E402

from ui import Page, centre_back_glyph


class SettingsView(Page):
    """Model picker skeleton — a button on Home, not a view in a bar."""

    def __init__(self, trail) -> None:
        super().__init__()
        self.header = PageHeader(trail)
        centre_back_glyph(self.header)
        self.append(self.header)
        self.append(EmptyState(
            "No models yet",
            "Pick or download a model when the Settings view is ready.",
            lumaui_icon("settings"),
        ))
