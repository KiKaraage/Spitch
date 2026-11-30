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
    ROLE_ORDER,
    challenger_by_id,
    files_for,
    local_path,
    roles_for,
    sherpa_files,
)
from scoring import score_phrase

DEFAULT_MODEL = challenger_by_id(DEFAULT_CHALLENGER).repo  # a HF id, for saved rows

# A fixed level, not a calibrated noise floor: anything quieter than this is
# refused before scoring. A Whisper model happily "hears" text in pure silence.
SILENCE_RMS = 0.01


class SilentRecording(Exception):
    """The recording was too quiet to be worth transcribing or scoring."""


def audio_level(samples) -> float:
    """Root-mean-square level of a waveform, from 0.0 (silence) upward."""
    values = list(samples)
    if not values:
        return 0.0
    return (sum(value * value for value in values) / len(values)) ** 0.5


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
    """Wraps one sherpa-onnx model loaded from local ONNX files.

    Whisper, Moonshine and Parakeet TDT all have sherpa-onnx factories, so one
    runtime covers the whole catalogue; only the file roles differ.
    """

    def __init__(self, model_id: str = DEFAULT_MODEL, files=None, label: str | None = None,
                 family: str | None = None, language: str | None = None) -> None:
        spec = self._curated(model_id)
        self.model_id = model_id
        self.label = label or model_id
        self.files = tuple(files) if files else self._curated_files(model_id)
        self.family = family or (spec.family if spec is not None else "whisper")
        self.language = language if language is not None else (spec.language if spec else "")
        self._recognizer = None

    @staticmethod
    def _curated(model_id: str):
        return next((item for item in CURATED if item.repo == model_id), None)

    @staticmethod
    def _curated_files(model_id: str) -> tuple[str, ...]:
        spec = Recognizer._curated(model_id)
        return files_for(spec) if spec is not None else ()

    def paths(self) -> tuple[Path, ...]:
        """Resolve the model files to local absolute paths, in factory order."""
        if self.family == "whisper":
            encoder, decoder, tokens = sherpa_files(self.files)
            names = (encoder, decoder, tokens)
        else:
            roles = roles_for(self.family, self.files)
            names = tuple(roles[role] for role in ROLE_ORDER[self.family])
        return tuple(local_path(self.model_id, name) for name in names)

    def available(self) -> bool:
        return importlib.util.find_spec("sherpa_onnx") is not None

    def status(self) -> str:
        if not self.files:
            return "Manage your challengers on the Home screen."
        if not all(path.is_file() for path in self.paths()):
            return f"{self.label} is not downloaded — manage your challengers on the Home screen."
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
        paths = self.paths()
        for path in paths:
            if not path.is_file():
                raise RuntimeError(f"{self.label} is not downloaded — manage your challengers on the Home screen.")
        import sherpa_onnx

        roles = dict(zip(ROLE_ORDER[self.family], (str(path) for path in paths)))
        factory = sherpa_onnx.OfflineRecognizer
        if self.family == "whisper":
            # "" means auto-detect the language for the multilingual models;
            # the English-only ones are given "en" by the catalogue.
            self._recognizer = factory.from_whisper(
                encoder=roles["encoder"], decoder=roles["decoder"], tokens=roles["tokens"],
                language=self.language, num_threads=4,
            )
        elif self.family == "moonshine":
            self._recognizer = factory.from_moonshine(
                preprocessor=roles["preprocessor"], encoder=roles["encoder"],
                uncached_decoder=roles["uncached_decoder"],
                cached_decoder=roles["cached_decoder"], tokens=roles["tokens"], num_threads=4,
            )
        elif self.family == "parakeet_tdt":
            self._recognizer = factory.from_transducer(
                encoder=roles["encoder"], decoder=roles["decoder"], joiner=roles["joiner"],
                tokens=roles["tokens"], num_threads=4,
            )
        else:
            raise RuntimeError(f"{self.label} needs a runner this build does not have.")
        if on_progress:
            on_progress("Model ready.")

    def transcribe(self, wav_path: str | Path, on_progress=None) -> str:
        rate, samples = _samples(wav_path)
        if audio_level(samples) < SILENCE_RMS:
            raise SilentRecording("Nothing loud enough — move closer and speak a little louder.")
        self.load(on_progress)
        if on_progress:
            on_progress("Listening to the recording…")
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
