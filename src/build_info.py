#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read the build stamp shown in About. Pure Python, so it can be unit-tested."""

from __future__ import annotations

import importlib.util
import os
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

# Mirrors luma-app.toml and the current release in the metainfo. The manifest
# does not install the TOML, so About reads this constant rather than parsing a
# file that may not be there.
VERSION = "1.0.0"
UNKNOWN = "unknown"
_INSTALLED_STAMP = Path("/app/share/io.github.kikaraage.Spitch/_build_info_generated.py")


def stamp_paths() -> tuple[Path, ...]:
    """Where a stamp may live: an explicit override, Flatpak, then source."""
    override = os.environ.get("SPITCH_BUILD_STAMP")
    if override:
        return (Path(override),)
    source = Path(__file__).resolve().parent.parent / "tools" / "_build_info_generated.py"
    return (_INSTALLED_STAMP, source)


def _stamp() -> ModuleType | None:
    for path in stamp_paths():
        if not path.is_file():
            continue
        spec = importlib.util.spec_from_file_location("spitch_build_stamp", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception:
            # A broken stamp is not worth taking down the whole app; About
            # shows "unknown" instead of guessing a build identity.
            continue
        return module
    return None


def _value(name: str) -> str:
    stamp = _stamp()
    value = getattr(stamp, name, UNKNOWN) if stamp is not None else UNKNOWN
    return str(value).strip() or UNKNOWN


def build_commit() -> str:
    return _value("BUILD_COMMIT")


def build_timestamp() -> str:
    return _value("BUILD_TIMESTAMP")


def display_version() -> str:
    return f"{VERSION} ({build_commit()})"


def local_build_date() -> str:
    """The build stamp in the user's local time, or the raw value if unreadable."""
    raw = build_timestamp()
    try:
        utc = datetime.strptime(raw, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return raw
    local = utc.replace(tzinfo=timezone.utc).astimezone()
    label = local.strftime("%d %b %Y, %H:%M")
    zone = local.tzname()
    return f"{label} {zone}" if zone else label
