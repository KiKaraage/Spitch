#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Shared tokens and small helpers for Spitch's LumaUI pages."""

from __future__ import annotations

import math
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, Gio, Graphene, Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    PageHeader,
    TypeLabel,
    icons,
    lumaui_icon,
)
from luma_appkit.lumaui_tokens import GUTTER, INSET, MESSAGE_BUBBLE  # noqa: E402

# LumaUI metrics rather than hand-set pixels: the cards pad themselves through
# their ``padded`` class, the page needs an inset inside the island, and the
# gap between the two play panes is the fold gutter — centred on the crease
# because the panes are equal halves. With no action bar there is no bar
# clearance: the whole island belongs to the page.
PAGE_INSET = INSET["card_padding"]            # 16px, Luma's inset card padding
PAGE_MARGIN = 20                              # the page's inset inside the island
HOME_GAP = INSET["card_padding"] // 2          # 8px, the gap above Home's first card
PANE_GUTTER = GUTTER["phone"]                 # 16px, the fold gutter
# LumaUI's 720 measure (BAR["doc"]["narrow_max_width"], ACTION_CENTER["editor_width"]):
# long content stops growing at tablet width instead of stretching to the window.
CONTENT_MAX_WIDTH = 720
HOME_MAX_WIDTH = 720                          # tablet/desktop cap on Home's scroll content
DAILY_GOAL = 3


def title(text: str) -> TypeLabel:
    return TypeLabel(text, role="label")


def centre_back_glyph(header: PageHeader) -> None:
    """Centre LumaUI 0.1's icon-only back glyph inside its 30px button.

    The kit packs the 20px chevron at x=0, so it looks off-centre. A
    CentreBox keeps the button's size and centres the glyph. The glyph must
    be unparented first: GTK will not move a child that still has a parent.
    """
    back = header.bar.back
    glyph = header.bar.back_glyph
    glyph.unparent()
    back_centre = Gtk.CenterBox()
    back_centre.set_center_widget(glyph)
    back.set_child(back_centre)


def svg_image(name: str, size: int) -> Gtk.Widget:
    """A big icon drawn from its SVG, not a theme glyph scaled into blur.

    LumaUI registers Lucide glyphs with the icon theme for small controls, but
    a symbolic theme icon is bitmap-scaled when asked for 64px+. The same glyph
    ships as an SVG in the kit; loading it as a texture keeps every size sharp.
    Falls back to the themed icon when the SVG is not installed.
    """
    file_name = f"lumaui-{name}-symbolic.svg"
    for folder in icons.search_paths():
        path = Path(folder) / file_name
        if path.is_file():
            texture = Gdk.Texture.new_from_file(Gio.File.new_for_path(str(path)))
            picture = Gtk.Picture.new_for_paintable(texture)
            picture.set_size_request(size, size)
            picture.set_can_shrink(True)
            picture.add_css_class("lumaui-t-accent")
            return picture
    fallback = Gtk.Image(icon_name=lumaui_icon(name))
    fallback.set_pixel_size(size)
    return fallback


class SoundPattern(Gtk.Widget):
    """A static halftone field behind the Welcome column.

    A plain widget snapshots a grid of circles whose radius shrinks from the
    top of the field to the bottom, the way a halftone ramp reads darker at its
    thick end. A soft radial fade clears the edges, the dots sit behind the
    words, and nothing animates. The colour is LumaUI's ``luma_accent`` token.
    """

    __gtype_name__ = "SpitchSoundPattern"

    def __init__(self) -> None:
        super().__init__(hexpand=True, vexpand=True,
                         accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.set_can_target(False)

    def do_measure(self, orientation, _for_size) -> tuple[int, int, int, int]:
        # A plain widget has no natural size; give the field one so the overlay
        # allocates it, then hexpand/vexpand let it fill the available surface.
        if orientation == Gtk.Orientation.HORIZONTAL:
            return 280, 280, -1, -1
        return 200, 200, -1, -1

    def do_snapshot(self, snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return
        found, accent = self.get_style_context().lookup_color("luma_accent")
        colour = accent if found else self.get_color()
        cr = snapshot.append_cairo(Graphene.Rect().init(0, 0, width, height))

        field_w, field_h = width * 0.94, height * 0.88
        left, top = (width - field_w) / 2, (height - field_h) / 2
        cx, cy = width / 2, height / 2
        limit = max(1.0, (min(field_w, field_h) / 2) ** 2)
        step = 15.0
        for row in range(max(1, int(field_h / step))):
            y = top + row * step
            # Halftone ramp: big dots at the top, shrinking to small at the foot.
            down = max(0.0, min(1.0, (y - top) / field_h))
            radius = 1.1 + 5.9 * (1.0 - down) ** 1.15
            for column in range(max(1, int(field_w / step))):
                x = left + (column + 0.5 * (row % 2)) * step
                dx, dy = x - cx, y - cy
                distance = (dx * dx + dy * dy) / limit
                if distance > 1.0:
                    continue
                # A long ramp: only the middle reaches full strength, so the
                # pattern dissolves into the page instead of ending in a band.
                fade = (1.0 - math.sqrt(distance)) ** 1.4
                cr.set_source_rgba(colour.red, colour.green, colour.blue,
                                   0.10 * fade)
                cr.arc(x, y, radius, 0, 2 * math.pi)
                cr.fill()


def hero_art() -> Gtk.Widget:
    """The Welcome background pattern only; the logo lives in the column."""
    return SoundPattern()


class Page(Gtk.Box):
    """A plain page for the island — LumaUI apps don't wrap a whole page in a Card.

    LumaUI adds the phone's status-bar inset to the island; the top margin gives
    the content breathing room below it. With no floating action bar the bottom
    inset only needs the same small margin as the other sides.
    """

    def __init__(self) -> None:
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL, spacing=12,
            margin_top=PAGE_MARGIN, margin_bottom=PAGE_MARGIN,
            margin_start=PAGE_MARGIN, margin_end=PAGE_MARGIN,
        )
