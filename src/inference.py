#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""On-device transcription through sherpa-onnx, then clarity scoring.

The runtime and model files are optional and loaded lazily, so the app opens
in Preview without them. Settings downloads the three ONNX/token files a
sherpa-onnx Whisper challenger needs; this module turns a recording into words
using whichever challenger the player selected.
"""

from __future__ import annotations

import array
import importlib.util
import wave
from pathlib import Path

from models import (
    CURATED,
    DEFAULT_CHALLENGER,
    challenger_by_id,
    files_for,
    local_path,
    sherpa_files,
)
from scoring import score_phrase

DEFAULT_MODEL = challenger_by_id(DEFAULT_CHALLENGER).repo  # a HF id, for saved rows


def _samples(path: str | Path) -> tuple[int, list[float]]:
    """Read a 16 kHz mono WAV as floats; sherpa-onnx takes a plain float list."""
    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        frames = handle.readframes(handle.getnframes())
    if width == 2:
        raw = array.array("h")
        raw.frombytes(frames)
        samples = [value / 32768.0 for value in raw]
    elif width == 4:
        raw = array.array("i")
        raw.frombytes(frames)
        samples = [value / 2147483648.0 for value in raw]
    else:
        raise ValueError("Only 16- or 32-bit PCM recordings can be transcribed.")
    if channels > 1:
        samples = samples[::channels]
    return rate, samples


class Recognizer:
    """Wraps one sherpa-onnx Whisper model loaded from local ONNX files."""

    def __init__(self, model_id: str = DEFAULT_MODEL, files=None, label: str | None = None) -> None:
        self.model_id = model_id
        self.label = label or model_id
        self.files = tuple(files) if files else self._curated_files(model_id)
        self.language = ""
        self._recognizer = None

    @staticmethod
    def _curated_files(model_id: str) -> tuple[str, ...]:
        for challenger in CURATED:
            if challenger.repo == model_id:
                return files_for(challenger)
        return ()

    def paths(self) -> tuple[Path, Path, Path]:
        """Resolve the encoder, decoder and tokens to local absolute paths."""
        encoder, decoder, tokens = sherpa_files(self.files)
        return (local_path(self.model_id, encoder),
                local_path(self.model_id, decoder),
                local_path(self.model_id, tokens))

    def available(self) -> bool:
        return importlib.util.find_spec("sherpa_onnx") is not None

    def status(self) -> str:
        if not self.files:
            return "Choose a challenger in Settings."
        if not all(path.is_file() for path in self.paths()):
            return f"{self.label} is not downloaded — open Settings to get it."
        if not self.available():
            return "sherpa-onnx is not installed — add requirements-speech.txt."
        return f"sherpa-onnx ready · {self.label}"

    def load(self, on_progress=None) -> None:
        if self._recognizer is not None:
            return
        if not self.available():
            raise RuntimeError(
                "Install the speech extras first: pip install -r requirements-speech.txt"
            )
        encoder, decoder, tokens = self.paths()
        for path in (encoder, decoder, tokens):
            if not path.is_file():
                raise RuntimeError(f"{self.label} is not downloaded — open Settings to get it.")
        import sherpa_onnx

        self._recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(encoder), decoder=str(decoder), tokens=str(tokens), num_threads=4,
        )
        if on_progress:
            on_progress("Model ready.")

    def transcribe(self, wav_path: str | Path, on_progress=None) -> str:
        self.load(on_progress)
        if on_progress:
            on_progress("Listening to the recording…")
        rate, samples = _samples(wav_path)
        stream = self._recognizer.create_stream()
        stream.accept_waveform(rate, samples)
        self._recognizer.decode_stream(stream)
        return stream.result.text.strip()


def transcribe(wav_path: str | Path, model_id: str = DEFAULT_MODEL, on_progress=None,
               recognizer: Recognizer | None = None, files=None) -> str:
    """Run the selected challenger over a recording and return what it heard."""
    engine = recognizer or Recognizer(model_id, files=files)
    return engine.transcribe(wav_path, on_progress)


def clarity(target: str, heard: str) -> int:
    """Compare the heard words with the prompt and return a 0-100 score."""
    return int(score_phrase(target, heard)["score"])
