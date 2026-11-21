#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""On-device inference: turn a recording into words, then score clarity.

The model-facing code lives here rather than in the play page. Heavy imports
stay lazy so the app still opens in Preview where the model packages are absent.
"""

from __future__ import annotations

from pathlib import Path

from scoring import score_phrase

DEFAULT_MODEL = "Xenova/whisper-tiny.en"


class Recognizer:
    """Wraps an ONNX Whisper pipeline loaded from Hugging Face."""

    def __init__(self, model_id: str = DEFAULT_MODEL) -> None:
        self.model_id = model_id
        self._pipe = None

    def available(self) -> bool:
        try:
            import onnxruntime  # noqa: F401
            import transformers  # noqa: F401
            import optimum.onnxruntime  # noqa: F401
            return True
        except ImportError:
            return False

    def status(self) -> str:
        if self.available():
            return f"ONNX engine ready · model {self.model_id}"
        return "ONNX engine not installed here — use the demo box to play."

    def load(self, on_progress=None) -> None:
        """Download (once) and build the transcription pipeline."""
        if self._pipe is not None and getattr(self, "_loaded_id", None) == self.model_id:
            return
        if not self.available():
            raise RuntimeError(
                "Install the speech extras first: pip install -r requirements-speech.txt"
            )
        from optimum.onnxruntime import ORTModelForSpeechSeq2Seq
        from transformers import pipeline

        model = ORTModelForSpeechSeq2Seq.from_pretrained(self.model_id, export=False)
        self._pipe = pipeline(
            "automatic-speech-recognition",
            model=model,
            tokenizer=self.model_id,
            feature_extractor=self.model_id,
        )
        self._loaded_id = self.model_id
        if on_progress:
            on_progress("Model ready.")

    def transcribe(self, wav_path: str | Path, on_progress=None) -> str:
        self.load(on_progress)
        if on_progress:
            on_progress("Listening to the recording…")
        result = self._pipe(str(wav_path), chunk_length_s=30, stride_length_s=5)
        text = result.get("text", "") if isinstance(result, dict) else str(result)
        return text.strip()


def transcribe(wav_path: str | Path, model_id: str = DEFAULT_MODEL, on_progress=None) -> str:
    """Run the Whisper model over a recording and return what it heard."""
    return Recognizer(model_id).transcribe(wav_path, on_progress)


def clarity(target: str, heard: str) -> int:
    """Compare the heard words with the prompt and return a 0-100 score."""
    return int(score_phrase(target, heard)["score"])
