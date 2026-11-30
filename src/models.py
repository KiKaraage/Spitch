#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Challenger catalogue, hidden quant choices and model downloads.

Pure Python: no GTK and no I/O beyond the two small Hugging Face HTTP calls.
Settings renders the user-facing fields; the quant variants stay behind the
resolver. All curated challengers are sherpa-onnx Whisper ONNX models, so a
"bring your own" repo has to supply the same three file roles: encoder, decoder
and tokens.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from paths import in_source_checkout  # noqa: E402

HF_API = "https://huggingface.co/api/models/{repo}?blobs=true"
HF_RESOLVE = "https://huggingface.co/{repo}/resolve/main/{filename}"
REPO_PATTERN = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")


MODEL_RELEASE = {
    "whisper": "September 2022",
    "distil_small": "December 2023",
    "distil_medium": "October 2023",
    "distil": "December 2023",
    "parakeet": "May 2025",
    "moonshine": "October 2024",
}

# File roles in the order a sherpa-onnx factory expects them.
ROLE_ORDER = {
    "whisper": ("encoder", "decoder", "tokens"),
    "moonshine": ("preprocessor", "encoder", "uncached_decoder", "cached_decoder", "tokens"),
    "parakeet_tdt": ("encoder", "decoder", "joiner", "tokens"),
}


@dataclass(frozen=True)
class Challenger:
    """One bundled challenger, as data rather than UI code."""

    id: str
    name: str
    description: str
    languages: str
    repo: str
    variants: dict[str, tuple[str, ...]]
    size_mb: int
    family: str = "whisper"
    language: str = ""
    release: str = ""

    @property
    def engine(self) -> str:
        return "sherpa-onnx"


def roles_for(family: str, files) -> dict[str, str]:
    """Name each file by the role its sherpa-onnx factory expects."""
    order = ROLE_ORDER.get(family)
    if order is None:
        raise ValueError(f"Unsupported challenger family {family!r}.")
    names = tuple(files)
    if len(names) != len(order):
        raise ValueError(f"A {family} challenger needs {', '.join(order)}.")
    return dict(zip(order, names))


# The settled challengers. The repos and file names are the sherpa-onnx
# Whisper conversions measured in t-b3nch; nothing here is downloaded until a
# player picks it. The full-precision variant is only exposed to the resolver,
# never to the UI: this host has no model with a usable f16 export.
CURATED: tuple[Challenger, ...] = (
    Challenger(
        id="whisper-tiny",
        name="Whisper Tiny",
        description="A fast all-rounder for getting started.",
        languages="All 20 languages",
        repo="csukuangfj/sherpa-onnx-whisper-tiny",
        variants={
            "int8": ("tiny-encoder.int8.onnx", "tiny-decoder.int8.onnx", "tiny-tokens.txt"),
            "full": ("tiny-encoder.onnx", "tiny-decoder.onnx", "tiny-tokens.txt"),
        },
        size_mb=103,
        release=MODEL_RELEASE["whisper"],
    ),
    Challenger(
        id="whisper-base",
        name="Whisper Base",
        description="A balanced step up for longer sentences.",
        languages="All 20 languages",
        repo="csukuangfj/sherpa-onnx-whisper-base",
        variants={
            "int8": ("base-encoder.int8.onnx", "base-decoder.int8.onnx", "base-tokens.txt"),
            "full": ("base-encoder.onnx", "base-decoder.onnx", "base-tokens.txt"),
        },
        size_mb=161,
        release=MODEL_RELEASE["whisper"],
    ),
    Challenger(
        id="whisper-small",
        name="Whisper Small",
        description="The most careful of the multilingual models.",
        languages="All 20 languages",
        repo="csukuangfj/sherpa-onnx-whisper-small",
        variants={
            "int8": ("small-encoder.int8.onnx", "small-decoder.int8.onnx", "small-tokens.txt"),
            "full": ("small-encoder.onnx", "small-decoder.onnx", "small-tokens.txt"),
        },
        size_mb=374,
        release=MODEL_RELEASE["whisper"],
    ),
    Challenger(
        id="distil-small.en",
        name="Distil Small",
        description="A compact English-only model.",
        languages="English only",
        repo="csukuangfj/sherpa-onnx-whisper-distil-small.en",
        variants={
            "int8": ("distil-small.en-encoder.int8.onnx",
                     "distil-small.en-decoder.int8.onnx", "distil-small.en-tokens.txt"),
            "full": ("distil-small.en-encoder.onnx",
                     "distil-small.en-decoder.onnx", "distil-small.en-tokens.txt"),
        },
        size_mb=298,
        language="en",
        release=MODEL_RELEASE["distil_small"],
    ),
    Challenger(
        id="distil-medium.en",
        name="Distil Medium",
        description="A larger English-only model.",
        languages="English only",
        repo="csukuangfj/sherpa-onnx-whisper-distil-medium.en",
        variants={
            "int8": ("distil-medium.en-encoder.int8.onnx",
                     "distil-medium.en-decoder.int8.onnx", "distil-medium.en-tokens.txt"),
            "full": ("distil-medium.en-encoder.onnx",
                     "distil-medium.en-decoder.onnx", "distil-medium.en-tokens.txt"),
        },
        size_mb=572,
        language="en",
        release=MODEL_RELEASE["distil_medium"],
    ),
    Challenger(
        id="moonshine-tiny",
        name="Moonshine Tiny",
        description="A quick model for short English sentences.",
        languages="English only",
        repo="csukuangfj/sherpa-onnx-moonshine-tiny-en-int8",
        variants={
            "int8": ("preprocess.onnx", "encode.int8.onnx",
                     "uncached_decode.int8.onnx", "cached_decode.int8.onnx", "tokens.txt"),
        },
        size_mb=123,
        family="moonshine",
        language="en",
        release=MODEL_RELEASE["moonshine"],
    ),
    Challenger(
        id="parakeet-tdt-0.6b",
        name="Parakeet TDT 0.6B",
        description="A larger model capable of translating larger English audio.",
        languages="English only",
        repo="csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8",
        variants={
            "int8": ("encoder.int8.onnx", "decoder.int8.onnx",
                     "joiner.int8.onnx", "tokens.txt"),
        },
        size_mb=660,
        family="parakeet_tdt",
        language="en",
        release=MODEL_RELEASE["parakeet"],
    ),
)

DEFAULT_CHALLENGER = CURATED[0].id


def challenger_by_id(challenger_id: str) -> Challenger | None:
    """Look up a bundled challenger by its stable id."""
    return next((item for item in CURATED if item.id == challenger_id), None)


def supports_language(challenger: Challenger, code: str) -> bool:
    """True when the challenger covers ``code``: multilingual (no pinned language) or an exact match."""
    if not challenger.language:
        return True
    return challenger.language == code


def resolve_precision(device_supports_f16: bool = False) -> str:
    """Pick a quant variant without showing it in Settings.

    CPU gets int8. The full-precision files are reserved for a device that
    reports 16-bit storage; none of the shipped sherpa conversions has an f16
    export, so that path is not reachable on this host.
    """
    return "full" if device_supports_f16 else "int8"


def files_for(challenger: Challenger, device_supports_f16: bool = False) -> tuple[str, ...]:
    """The files a bundled challenger needs at the resolved precision."""
    variant = resolve_precision(device_supports_f16)
    # Only the Whisper conversions ship a full-precision pair; the other
    # families keep their int8 files whatever the device reports.
    return challenger.variants.get(variant, challenger.variants["int8"])


def size_label(megabytes: int) -> str:
    """One consistent size string, used in rows, progress and confirmation."""
    return f"{megabytes} MB"


def compact_languages(challenger: Challenger) -> str:
    """The short language phrase for a challenger's sublabel."""
    digits = re.search(r"\d+", challenger.languages)
    return f"{digits.group(0)} languages" if digits else "English only"


def sublabel(challenger: Challenger) -> str:
    """The one compact line under a challenger's name: coverage, size and model date."""
    base = f"{compact_languages(challenger)} · {size_label(challenger.size_mb)}"
    if challenger.release:
        return f"{base} · {challenger.release}"
    return base


def installed_label(challenger: Challenger) -> str:
    """The plain confirmation shown after a download succeeds."""
    return f"{challenger.name} installed · {sublabel(challenger)}"


def model_name(challenger_id: str) -> str:
    item = challenger_by_id(challenger_id)
    return item.name if item is not None else challenger_id


def model_release(challenger_id: str) -> str:
    item = challenger_by_id(challenger_id)
    return item.release if item is not None else ""


def release_suffix(challenger_id: str) -> str:
    r = model_release(challenger_id)
    return f" ({r})" if r else ""


def model_dir() -> Path:
    """Where downloaded models live; the source tree keeps them in local/."""
    override = os.environ.get("SPITCH_MODEL_DIR")
    if override:
        return Path(override)
    if in_source_checkout():
        project = Path(__file__).resolve().parent.parent
        return project / ".playground" / "local" / "models"
    xdg = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(xdg) / "spitch" / "models"


def repo_slug(repo: str) -> str:
    """A directory-safe name for a Hugging Face id."""
    return re.sub(r"[^A-Za-z0-9._-]+", "__", repo)


def repo_dir(repo: str) -> Path:
    return model_dir() / repo_slug(repo)


def local_path(repo: str, filename: str) -> Path:
    # A repo supplies its own files; never let one write outside its folder.
    return repo_dir(repo) / Path(filename).name


def is_installed(repo: str, files) -> bool:
    """True when every needed file is already on this device."""
    return all(local_path(repo, name).is_file() and local_path(repo, name).stat().st_size
               for name in files)


def parse_repo(text: str) -> str:
    """Accept a Hugging Face `publisher/model` id or a URL pointing at one."""
    value = text.strip()
    for prefix in ("https://huggingface.co/", "http://huggingface.co/"):
        if value.startswith(prefix):
            value = value[len(prefix):]
    value = value.rstrip("/")
    if value.endswith(".git"):
        value = value[:-4]
    if not REPO_PATTERN.match(value):
        raise ValueError("Enter a public Hugging Face id, like publisher/model.")
    return value


@dataclass(frozen=True)
class RepoFile:
    name: str
    size: int


def parse_repo_files(payload: dict) -> tuple[RepoFile, ...]:
    """Read `GET /api/models/{repo}?blobs=true` into name-and-size rows."""
    siblings = payload.get("siblings")
    if not isinstance(siblings, list):
        raise ValueError("That model did not return a file list.")
    files = []
    for item in siblings:
        name = item.get("rfilename") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name or name.endswith("/"):
            continue
        size = item.get("size") if isinstance(item, dict) else 0
        if not isinstance(size, int) or size < 0:
            size = 0
        files.append(RepoFile(name, size))
    return tuple(sorted(files, key=lambda item: item.name))


def fetch_repo_files(repo: str, opener=None, timeout: int = 15) -> tuple[RepoFile, ...]:
    """Fetch the public file list. `opener` is injectable for headless tests."""
    url = HF_API.format(repo=quote(repo, safe="/"))
    try:
        with (opener or urlopen)(url, timeout=timeout) as response:
            payload = json.load(response)
    except HTTPError as exc:
        if exc.code in (401, 403, 404):
            raise ValueError("That repo is private, gated or missing — public models only.") from exc
        raise ValueError(f"Could not reach Hugging Face ({exc.code}).") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ValueError("Could not reach Hugging Face. Check the connection and try again.") from exc
    return parse_repo_files(payload)


def download_url(repo: str, filename: str) -> str:
    return HF_RESOLVE.format(repo=quote(repo, safe="/"),
                             filename=quote(filename, safe="/"))


def download_files(repo: str, files, dest: Path, on_progress=None,
                   opener=None, timeout: int = 60, control=None) -> Path:
    """Download the chosen files into `dest`, skipping ones already there.

    `on_progress(fraction, filename)` runs on the calling thread. A partial
    file is written as `.part` and renamed only once it is complete, so a
    failed download never looks like an installed model. `control`, when
    given, is asked to check for pause/cancel before each read; cancelling
    cleans the `.part` file up through the same failure path.
    """
    names = tuple(files)
    if not names:
        raise ValueError("Choose at least one file to download.")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    opener = opener or urlopen
    count = len(names)
    for index, name in enumerate(names):
        if control is not None:
            control.check()
        path = dest / Path(name).name
        if path.is_file() and path.stat().st_size:
            if on_progress:
                on_progress((index + 1) / count, name)
            continue
        part = path.with_name(path.name + ".part")
        try:
            with opener(download_url(repo, name), timeout=timeout) as response:
                raw = response.headers.get("Content-Length")
                expected = int(raw) if raw and raw.isdigit() else 0
                got = 0
                with part.open("wb") as handle:
                    while True:
                        if control is not None:
                            control.check()
                        chunk = response.read(256 * 1024)
                        if not chunk:
                            break
                        handle.write(chunk)
                        got += len(chunk)
                        if on_progress:
                            within = got / expected if expected else 0.0
                            on_progress(min((index + within) / count, 1.0), name)
            if part.stat().st_size == 0:
                raise ValueError(f"{name} came back empty.")
            os.replace(part, path)
        except Exception:
            part.unlink(missing_ok=True)
            raise
        if on_progress:
            on_progress((index + 1) / count, name)
    return dest


def sherpa_files(files) -> tuple[str, str, str]:
    """The three file roles sherpa-onnx Whisper needs, from a user's choice."""
    names = [str(name) for name in files]
    encoder = [name for name in names
               if name.lower().endswith(".onnx") and "encoder" in name.lower()]
    decoder = [name for name in names
               if name.lower().endswith(".onnx") and "decoder" in name.lower()]
    tokens = [name for name in names
              if name.lower().endswith(".txt") and "token" in name.lower()]
    if len(encoder) != 1 or len(decoder) != 1 or len(tokens) != 1:
        raise ValueError(
            "A sherpa-onnx challenger needs one encoder .onnx, one decoder .onnx "
            "and one tokens .txt file."
        )
    return encoder[0], decoder[0], tokens[0]


def infer_engine(files) -> str:
    """Name the engine implied by a file list (used to reject unsupported BYO)."""
    try:
        sherpa_files(files)
    except ValueError:
        pass
    else:
        return "sherpa-onnx"
    names = [str(name).lower() for name in files]
    if any(name.endswith(".gguf") for name in names):
        return "gguf"
    if "model.bin" in names:
        return "ctranslate2"
    if any(name.endswith(".safetensors") for name in names):
        return "transformers"
    return "unknown"
