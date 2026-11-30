#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Download operations and model-file management for challengers.

The UI owns the buttons and the progress display; this module owns the worker
thread and the files. It has no GTK import, so the pause/cancel lifecycle and
the on-device files can be tested headlessly. `models.download_files` stays the
single place that talks to Hugging Face and writes `.part` files; this module
adds the cooperative control and the delete/installed-size helpers around it.
"""

from __future__ import annotations

import threading
from pathlib import Path

import json
import urllib.error
import urllib.parse
import urllib.request

from models import (  # noqa: F401
    challenger_by_id,
    download_files,
    local_path,
    release_suffix,
    repo_dir,
)

HF_RELEASE_API = "https://huggingface.co/api/models/{repo}/revision/main"


def _hf_release_meta(repo: str) -> dict | None:
    url = HF_RELEASE_API.format(repo=urllib.parse.quote(repo, safe="/"))
    try:
        import json as _js
        import urllib.request as _ul
        with _ul.urlopen(url, timeout=15) as r:
            return _js.load(r)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def model_update_date(repo: str) -> str:
    if challenger_by_id(repo) is not None:
        return ""
    meta = _hf_release_meta(repo)
    if not meta:
        return ""
    lm = meta.get("lastModified")
    if not lm:
        return ""
    try:
        from datetime import datetime
        return datetime.fromisoformat(lm.replace("Z", "+00:00")).strftime("%B %Y")
    except ValueError:
        return lm


class DownloadCancelled(Exception):
    """The person stopped a download before it finished."""


class DownloadControl:
    """A pause/cancel signal handed to `models.download_files`.

    `check()` runs on the worker: it blocks while paused and raises when the
    person cancels, so no bytes are written while stopped and a cancelled
    download goes through the same `.part` cleanup as a failed one.
    """

    def __init__(self) -> None:
        self._paused = threading.Event()
        self._cancelled = threading.Event()

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    def cancel(self) -> None:
        self._cancelled.set()
        self._paused.clear()  # a paused worker must wake up and stop

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    def check(self) -> None:
        while self._paused.is_set() and not self._cancelled.is_set():
            self._paused.wait(0.1)
        if self._cancelled.is_set():
            raise DownloadCancelled("Download cancelled")


class DownloadManager:
    """One download at a time, with pause, resume and cancel.

    Callbacks run on the worker thread: the caller passes them through
    `GLib.idle_add` before touching widgets. `on_state(state, message)` gets
    ``downloading``, ``paused``, ``cancelled``, ``error`` or ``done``.
    """

    def __init__(self) -> None:
        self._control: DownloadControl | None = None
        self._thread: threading.Thread | None = None
        self.state = "idle"

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def paused(self) -> bool:
        return self._control is not None and self._control.paused

    def start(self, repo: str, files, dest: Path | None = None, *,
              on_progress=None, on_state=None, opener=None) -> bool:
        if self.busy:
            return False
        control = DownloadControl()
        self._control = control
        self.state = "downloading"
        names = tuple(files)
        folder = Path(dest) if dest is not None else None
        if on_state is not None:
            on_state("downloading", "")

        def work() -> None:
            try:
                download_files(repo, names, folder if folder is not None else repo_dir(repo),
                               on_progress=on_progress, opener=opener, control=control)
            except DownloadCancelled:
                self.state = "cancelled"
                if on_state is not None:
                    on_state("cancelled", "")
            except Exception as exc:  # network, disk or a bad file list
                self.state = "error"
                if on_state is not None:
                    on_state("error", str(exc))
            else:
                self.state = "done"
                if on_state is not None:
                    on_state("done", "")

        self._thread = threading.Thread(target=work, daemon=True,
                                        name=f"spitch-download-{repo}")
        self._thread.start()
        return True

    def pause(self) -> bool:
        if self.busy and self._control is not None and not self._control.paused:
            self._control.pause()
            self.state = "paused"
            return True
        return False

    def resume(self) -> bool:
        if self.busy and self._control is not None and self._control.paused:
            self._control.resume()
            self.state = "downloading"
            return True
        return False

    def cancel(self) -> bool:
        if self.busy and self._control is not None and not self._control.cancelled:
            self._control.cancel()
            self.state = "cancelled"
            return True
        return False

    def reset(self) -> None:
        """Release a finished job's control; keep its outcome as the last state."""
        if not self.busy:
            self._control = None
            self._thread = None


def installed_size(repo: str, files) -> int:
    """Bytes of a challenger that are actually on this device."""
    total = 0
    for name in files:
        path = local_path(repo, name)
        if path.is_file():
            total += path.stat().st_size
    return total


def remove_model(repo: str, files) -> list[str]:
    """Delete a challenger's downloaded files and any leftover `.part` files."""
    removed = []
    for name in files:
        path = local_path(repo, name)
        for candidate in (path, path.with_name(path.name + ".part")):
            if candidate.is_file():
                candidate.unlink()
                removed.append(candidate.name)
    return removed
