#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Shared tokens and small helpers for Spitch's LumaUI pages."""

from __future__ import annotations

import math
import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gio", "2.0")
gi.require_version("Graphene", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Graphene, Gtk  # noqa: E402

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


def asset_path(name: str) -> Path | None:
    """A shipped asset, in the Flatpak or in the source checkout."""
    path = (Path("/app/share/io.github.kikaraage.Spitch/data") if os.environ.get("SPITCH_INSTALLED")
            else Path(__file__).resolve().parent.parent / "data") / name
    return path if path.is_file() else None


class VectorArt(Gtk.Widget):
    """A vector drawn at a fixed logical size, whatever its source texture is.

    Gtk.Picture keeps the paintable's natural size, so a 3x raster would make
    the icon three times too big here. This plain widget measures to the size
    we asked for and snapshots the high-resolution texture into that box.
    """

    __gtype_name__ = "SpitchVectorArt"

    def __init__(self, texture: Gdk.Texture, size: int, name: str) -> None:
        super().__init__(accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.texture = texture
        self.size = size
        self.set_name(name)
        self.set_can_target(False)
        self.set_size_request(size, size)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)

    def do_measure(self, orientation, _for_size) -> tuple[int, int, int, int]:
        return self.size, self.size, -1, -1

    def do_snapshot(self, snapshot) -> None:
        width, height = self.get_width(), self.get_height()
        if width > 0 and height > 0:
            snapshot.append_texture(self.texture, Graphene.Rect().init(0, 0, width, height))


def centred_type(text: str, role: str, *, wrap: bool = True) -> TypeLabel:
    """A type label centred inside its card on both axes, not top-left."""
    label = TypeLabel(text, role=role, wrap=wrap)
    label.set_halign(Gtk.Align.CENTER)
    label.label.set_xalign(0.5)
    label.label.set_justify(Gtk.Justification.CENTER)
    return label


def svg_art(name: str, size: int) -> Gtk.Widget:
    """Draw one of Spitch's own SVGs sharp at any widget size.

    A themed icon or a GdkTexture loaded straight from a small SVG rasterises
    at the file's intrinsic size and then scales up, which blurs big art.
    Rasterising the vector ourselves at three times the widget size keeps it
    crisp even on a HiDPI screen; the widget then draws it at the asked size.
    """
    path = asset_path(name)
    if path is None:
        return svg_image("mic-vocal", size)
    scaled = max(1, size * 3)
    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), scaled, scaled, True)
    return VectorArt(Gdk.Texture.new_for_pixbuf(pixbuf), size, Path(name).stem)


def mic_art(size: int = 96) -> Gtk.Widget:
    """The freeform Spitch mic: a gradient capsule with symmetric voice arcs."""
    return svg_art("spitch-mic.svg", size)


HALFTONE_STEP = 15.0
HALFTONE_WASH_STEP = 18.0   # enlarged dot spacing for the post-transcript wash
HALFTONE_WASH_RADIUS_BOOST = 1.6  # make result dots visibly larger than backdrop


def _halftone(cr, width: int, height: int, colour, alpha: float, *,
              step: float = HALFTONE_STEP, radius_boost: float = 1.0) -> None:
    """Draw one faint dot field; alpha is a dot's strength at the centre.

    Welcome's backdrop and the play page's score wash share this drawing, so
    both use the same halftone ramp and edge dissolve.
    """
    field_w, field_h = width * 0.94, height * 0.88
    left, top = (width - field_w) / 2, (height - field_h) / 2
    cx, cy = width / 2, height / 2
    limit = max(1.0, (min(field_w, field_h) / 2) ** 2)
    for row in range(max(1, int(field_h / step))):
        y = top + row * step
        # Halftone ramp: big dots at the top, shrinking to small at the foot.
        down = max(0.0, min(1.0, (y - top) / field_h))
        radius = (1.1 + 5.9 * (1.0 - down) ** 1.15) * radius_boost
        for column in range(max(1, int(field_w / step))):
            x = left + (column + 0.5 * (row % 2)) * step
            dx, dy = x - cx, y - cy
            distance = (dx * dx + dy * dy) / limit
            if distance > 1.0:
                continue
            # A long ramp: only the middle reaches full strength, so the
            # pattern dissolves into the page instead of ending in a band.
            fade = (1.0 - math.sqrt(distance)) ** 1.4
            cr.set_source_rgba(colour.red, colour.green, colour.blue, alpha * fade)
            cr.arc(x, y, radius, 0, 2 * math.pi)
            cr.fill()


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
        _halftone(cr, width, height, colour, 0.10)


class ScoreWash(Gtk.Widget):
    """A tone-tinted halftone behind the speech pane.

    The colour is a LumaUI token, so light, dark, Frost and high contrast all
    follow the theme. It is presentation-only and never takes a click.
    Before transcription it shows a faint accent wash; after a score it fades
    in stronger and larger with the result's tone (green/amber/red).
    """

    __gtype_name__ = "SpitchScoreWash"
    # 0.1 idle · 0.2 listening · 0.3 result (enlarged dots), with cross-fades
    FADE_MS = 380
    IDLE_ALPHA = 0.10
    LISTENING_ALPHA = 0.20
    RESULT_ALPHA = 0.30

    def __init__(self) -> None:
        super().__init__(hexpand=True, vexpand=True,
                         accessible_role=Gtk.AccessibleRole.PRESENTATION)
        self.set_can_target(False)
        self.tone = "luma_accent"
        self._current_tone = "luma_accent"
        self._next_tone = "luma_accent"
        self.base_alpha = self.IDLE_ALPHA
        self._alpha_from = self.IDLE_ALPHA
        self._alpha_to = self.IDLE_ALPHA
        self._tone_t = 1.0  # 0→_from, 1→_to tone blend
        self._fade_start = 0
        self._tick_id = 0

    def do_measure(self, orientation, _for_size) -> tuple[int, int, int, int]:
        return 1, 1, -1, -1

    def do_snapshot(self, snapshot) -> None:
        if self.base_alpha <= 0.001:
            return
        width, height = self.get_width(), self.get_height()
        if width <= 0 or height <= 0:
            return
        # Cross-fade tone via intermediate color blend
        if self._tone_t >= 1.0 or self._current_tone == self._next_tone:
            name = self._next_tone
            found, colour = self.get_style_context().lookup_color(name)
            if not found:
                colour = self.get_color()
        else:
            found_a, ca = self.get_style_context().lookup_color(self._current_tone)
            found_b, cb = self.get_style_context().lookup_color(self._next_tone)
            if not found_a:
                ca = self.get_color()
            if not found_b:
                cb = self.get_color()
            t = self._tone_t
            colour = Gdk.RGBA()
            colour.red = ca.red + (cb.red - ca.red) * t
            colour.green = ca.green + (cb.green - ca.green) * t
            colour.blue = ca.blue + (cb.blue - ca.blue) * t
            colour.alpha = 1.0
        cr = snapshot.append_cairo(Graphene.Rect().init(0, 0, width, height))
        # Enlarge dots as we approach result opacity: subtle -> pronounced
        # but not heavy — step grows slightly, radius grows more.
        t = max(0.0, min(1.0,
                         (self.base_alpha - self.IDLE_ALPHA) /
                         max(0.001, self.RESULT_ALPHA - self.IDLE_ALPHA)))
        step = HALFTONE_STEP + (HALFTONE_WASH_STEP - HALFTONE_STEP) * t
        rboost = 1.0 + (HALFTONE_WASH_RADIUS_BOOST - 1.0) * t
        _halftone(cr, width, height, colour, self.base_alpha,
                  step=step, radius_boost=rboost)

    def set_score(self, score: int) -> None:
        """Pick the result tone without changing alpha yet."""
        self.tone = ("luma_green" if score >= 80 else
                     "luma_amber" if score >= 51 else "luma_destructive")

    def _stop_tick(self) -> None:
        if self._tick_id:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _animate_to(self, tone: str, alpha_to: float) -> None:
        self._stop_tick()
        # Snapshot current effective tone & alpha as the from-state
        if self._tone_t < 1.0:
            # Already mid-blend: capture the current visual as from
            self._current_tone = self._next_tone if self._tone_t >= 0.5 else self._current_tone
        else:
            self._current_tone = self._next_tone
        self._next_tone = tone
        self.tone = tone  # backward compat for set_score ordering
        self._alpha_from = self.base_alpha
        self._alpha_to = alpha_to
        self._tone_t = 0.0
        self._fade_start = GLib.get_monotonic_time()
        self._tick_id = self.add_tick_callback(self._fade_tick)

    def show_idle(self) -> None:
        """Faint 0.1 accent wash for pre-transcript / idle."""
        self._animate_to("luma_accent", self.IDLE_ALPHA)

    def show_listening(self) -> None:
        """0.2 accent wash while listening / transcribing."""
        self._animate_to("luma_accent", self.LISTENING_ALPHA)

    def reveal(self) -> None:
        """Fade to 0.4 with the scored green/amber/red tone."""
        # tone was already set by set_score(); animate from current alpha
        self._animate_to(self.tone, self.RESULT_ALPHA)

    def hide(self) -> None:
        """Fade out completely for summary / leaving page."""
        self._animate_to(self._next_tone, 0.0)

    def clear(self) -> None:
        """Back to idle with a fade."""
        self.show_idle()

    def _fade_tick(self, _widget, _clock) -> bool:
        elapsed_ms = (GLib.get_monotonic_time() - self._fade_start) / 1000
        t = min(1.0, elapsed_ms / self.FADE_MS)
        # ease-out quad
        e = 1.0 - (1.0 - t) * (1.0 - t)
        self.base_alpha = self._alpha_from + (self._alpha_to - self._alpha_from) * e
        self._tone_t = e
        self.queue_draw()
        if t >= 1.0:
            self._tick_id = 0
            self.base_alpha = self._alpha_to
            self._current_tone = self._next_tone
            self._tone_t = 1.0
            return False
        return True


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
