#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Shared tokens and small helpers for Spitch's LumaUI pages."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gio", "2.0")
from gi.repository import Gdk, Gio, Gtk  # noqa: E402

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


def hero_art() -> Gtk.Widget:
    """A faint repeated sound pattern fading down, with one SVG as the focus.

    The fade is an opacity gradient on the decorative rows; nothing is laid
    over the words. It is static, so a reduced-motion setting needs no special
    path. The glyphs take Luma's accent token and stay far below the primary
    button's contrast.
    """
    overlay = Gtk.Overlay()
    pattern = Gtk.Box(orientation=Gtk.Orientation.VERTICAL,
                      hexpand=True, vexpand=True)
    rows, columns = 4, 9
    for row in range(rows):
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,
                       homogeneous=True, hexpand=True)
        for _column in range(columns):
            glyph = icons.image("audio-lines", pixel_size=16)
            glyph.add_css_class("lumaui-t-accent")
            glyph.set_halign(Gtk.Align.CENTER)
            line.append(glyph)
        line.set_opacity(0.07 * (1 - row / rows))
        pattern.append(line)
    overlay.set_child(pattern)

    focal = svg_image("mic-vocal", 56)
    focal.set_halign(Gtk.Align.CENTER)
    focal.set_valign(Gtk.Align.CENTER)
    overlay.add_overlay(focal)
    return overlay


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
