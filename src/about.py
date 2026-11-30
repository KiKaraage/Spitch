#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""About: Juno's modal card layout, with Spitch's identity and real build stamp.

The card is composed in the same order and with the same spacing as Juno's:
a quiet close at the top right, the icon/title/developer, a clickable version,
then the description and local build date. The build metadata comes from the
generated stamp, never from a hand-written value.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from luma_appkit import (  # noqa: E402
    Button,
    Card,
    IconOnlyButton,
    LayerHost,
    Toast,
    TypeLabel,
    apply_type,
)

from build_info import display_version, local_build_date  # noqa: E402
from clipboard import write_text  # noqa: E402

APP_ID = "io.github.kikaraage.Spitch"
DESCRIPTION = "Challenge your speech against transcribing models"
DEVELOPER = "KiKaraage"


def _icon_path() -> Path | None:
    for candidate in (
        Path("/app/share/icons/hicolor/scalable/apps") / f"{APP_ID}.svg",
        Path(__file__).resolve().parent.parent / "data" / f"{APP_ID}.svg",
    ):
        if candidate.is_file():
            return candidate
    return None


def _column(spacing: int = 10, **props) -> Gtk.Box:
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing, **props)


def _row(spacing: int = 8, **props) -> Gtk.Box:
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing, **props)


def _spacer(height: int) -> Gtk.Box:
    return Gtk.Box(height_request=height)


def _text(value: str, role: str = "body", *, muted: bool = False,
          wrap: bool = False) -> TypeLabel:
    label = TypeLabel(str(value), role=role, wrap=wrap)
    if muted:
        apply_type(label.label, role, muted=True)
    return label


def _card() -> tuple[Card, Button, IconOnlyButton]:
    header = _row(0)
    header.set_halign(Gtk.Align.END)
    close = IconOnlyButton("x", "Close")
    header.append(close)

    identity = _column(6)
    path = _icon_path()
    if path is None:
        image = Gtk.Image.new_from_icon_name(APP_ID)
    else:
        image = Gtk.Image.new_from_file(str(path))
    image.set_pixel_size(64)
    image.set_halign(Gtk.Align.CENTER)
    identity.append(image)
    name = _text("Spitch", "title-1")
    name.set_halign(Gtk.Align.CENTER)
    identity.append(name)
    developer = _text(DEVELOPER, "body", muted=True)
    developer.set_halign(Gtk.Align.CENTER)
    identity.append(developer)
    identity.append(_spacer(8))
    version = Button(display_version(), variant="fill", size="sm")
    version.set_halign(Gtk.Align.CENTER)
    version.set_tooltip_text("Copy version")
    identity.append(version)

    details = _column(4)
    description = _text(DESCRIPTION, "body", wrap=True)
    description.set_halign(Gtk.Align.CENTER)
    description.label.set_xalign(0.5)
    details.append(description)
    built = _text("Built " + local_build_date(), "caption", muted=True)
    built.set_halign(Gtk.Align.CENTER)
    built.label.set_xalign(0.5)
    details.append(built)

    content = _column(0)
    content.append(header)
    content.append(_spacer(16))
    content.append(identity)
    content.append(_spacer(24))
    content.append(details)
    content.append(_spacer(16))
    card = Card(child=content, padded=True)
    card.add_css_class("lumaui-dialog")
    return card, version, close


def _copy_version(window: Gtk.Widget) -> None:
    if not write_text(display_version()):
        return
    host = getattr(window, "host", None)
    if host is not None:
        Toast.show(host, "Version copied", kind="done")


def show_about(window: Gtk.Widget) -> object:
    """Present the About card over the window; returns the modal handle."""
    card, version, close = _card()
    host = getattr(window, "layer_host", None)
    if not isinstance(host, LayerHost):
        host = LayerHost.window_host(window)
    handle = host.present_modal(card, initial_focus=close)
    version.connect("clicked", lambda *_: _copy_version(window))
    close.connect("clicked", lambda *_: handle.close())
    return handle
