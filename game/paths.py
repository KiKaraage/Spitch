"""Decide whether this process runs from a writable source checkout.

The Flatpak installs the app under /app/share with a `src/main.py` beside the
modules, so looking for that file alone mistakes the read-only installed copy
for a checkout and points writable data at /app/share. The installed launcher
sets SPITCH_INSTALLED; source runs and the unit suite do not.
"""

from __future__ import annotations

import os
from pathlib import Path


def in_source_checkout(root: Path | None = None) -> bool:
    """True only for a local checkout, never for the installed Flatpak copy."""
    if os.environ.get("SPITCH_INSTALLED"):
        return False
    project = root if root is not None else Path(__file__).resolve().parent.parent
    return (project / "src" / "main.py").exists()
