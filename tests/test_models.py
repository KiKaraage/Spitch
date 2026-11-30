"""Headless checks for the challenger catalogue, downloads and preferences."""

import array
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "game"))
sys.path.insert(0, str(ROOT / "src"))

WORK = tempfile.TemporaryDirectory()
os.environ["SPITCH_MODEL_DIR"] = str(Path(WORK.name) / "models")
os.environ["SPITCH_PREFS_FILE"] = str(Path(WORK.name) / "preferences.json")

import downloads  # noqa: E402
import inference  # noqa: E402
import models  # noqa: E402
import preferences  # noqa: E402


class FakeResponse:
    """A urlopen response with a known body and Content-Length header."""

    def __init__(self, body: bytes) -> None:
        self.body = body
        self.headers = {"Content-Length": str(len(body))}
        self.offset = 0

    def read(self, amount: int = -1) -> bytes:
        if self.offset >= len(self.body):
            return b""
        stop = len(self.body) if amount < 0 else min(self.offset + amount, len(self.body))
        chunk = self.body[self.offset:stop]
        self.offset = stop
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class ChallengerCopyTests(unittest.TestCase):
    def test_sizes_are_consistent_without_about(self):
        self.assertEqual(models.size_label(103), "103 MB")
        self.assertEqual(models.size_label(660), "660 MB")
        for item in models.CURATED:
            with self.subTest(challenger=item.id):
                self.assertIn(models.size_label(item.size_mb), models.sublabel(item))
                self.assertNotIn("about", models.sublabel(item))
                self.assertEqual(models.sublabel(item).count("MB"), 1)

    def test_sublabel_has_one_compact_language_phrase(self):
        tiny = models.challenger_by_id("whisper-tiny")
        distil = models.challenger_by_id("distil-small.en")
        distil_medium = models.challenger_by_id("distil-medium.en")
        self.assertEqual(models.sublabel(tiny), "20 languages · 103 MB · September 2022")
        self.assertEqual(models.sublabel(distil), "English only · 298 MB · December 2023")
        self.assertEqual(models.sublabel(distil_medium), "English only · 572 MB · October 2023")

    def test_success_repeats_the_same_facts(self):
        tiny = models.challenger_by_id("whisper-tiny")
        self.assertEqual(models.installed_label(tiny),
                         "Whisper Tiny installed · 20 languages · 103 MB · September 2022")


class CatalogueTests(unittest.TestCase):
    def test_named_challengers_with_user_facing_details(self):
        self.assertEqual(len(models.CURATED), 7)
        self.assertEqual([item.id for item in models.CURATED], [
            "whisper-tiny", "whisper-base", "whisper-small",
            "distil-small.en", "distil-medium.en", "moonshine-tiny", "parakeet-tdt-0.6b",
        ])
        for item in models.CURATED:
            with self.subTest(challenger=item.id):
                self.assertTrue(item.name)
                self.assertTrue(item.description)
                self.assertEqual(item.description.count("."), 1)
                self.assertNotIn("voice", item.description.lower())
                self.assertTrue(item.languages)
                self.assertIn("MB", models.sublabel(item))
                self.assertEqual(item.engine, "sherpa-onnx")
                self.assertTrue(item.repo.startswith("csukuangfj/sherpa-onnx-"))
                roles = models.roles_for(item.family, item.variants["int8"])
                self.assertEqual(len(roles), len(models.ROLE_ORDER[item.family]))
                self.assertEqual(roles["tokens"], item.variants["int8"][-1])
                self.assertGreater(item.size_mb, 0)

    def test_all_families_share_one_engine(self):
        families = {item.family for item in models.CURATED}
        self.assertEqual(families, {"whisper", "moonshine", "parakeet_tdt"})
        moonshine = models.challenger_by_id("moonshine-tiny")
        self.assertEqual(moonshine.language, "en")
        self.assertEqual(
            models.roles_for(moonshine.family, moonshine.variants["int8"])["preprocessor"],
            "preprocess.onnx",
        )
        parakeet = models.challenger_by_id("parakeet-tdt-0.6b")
        self.assertEqual(
            models.roles_for(parakeet.family, parakeet.variants["int8"])["joiner"],
            "joiner.int8.onnx",
        )
        # A challenger without a full-precision export keeps its int8 files.
        self.assertEqual(models.files_for(moonshine, True), moonshine.variants["int8"])

    def test_distil_models_are_honestly_english_only(self):
        for item in models.CURATED[-2:]:
            self.assertEqual(item.languages, "English only")
            self.assertTrue(models.sublabel(item).startswith("English only · "))

    def test_quant_is_hidden_behind_the_resolver(self):
        self.assertEqual(models.resolve_precision(False), "int8")
        self.assertEqual(models.resolve_precision(True), "full")
        tiny = models.challenger_by_id("whisper-tiny")
        self.assertIn("int8", models.files_for(tiny)[0])
        self.assertNotIn("quant", models.files_for(tiny)[0])
        self.assertNotIn("int8", models.files_for(tiny, True)[0])

    def test_lookup_and_engine_inference(self):
        self.assertIsNotNone(models.challenger_by_id("whisper-small"))
        self.assertIsNone(models.challenger_by_id("nope"))
        names = models.files_for(models.CURATED[0])
        self.assertEqual(models.infer_engine(names), "sherpa-onnx")
        self.assertEqual(models.infer_engine(("model.bin",)), "ctranslate2")
        self.assertEqual(models.infer_engine(("tiny.gguf",)), "gguf")
        self.assertEqual(models.infer_engine(("notes.txt",)), "unknown")


class RepoTests(unittest.TestCase):
    def test_repo_input_accepts_id_url_and_rejects_nonsense(self):
        expected = "someone/sherpa-onnx-model"
        self.assertEqual(models.parse_repo(expected), expected)
        self.assertEqual(models.parse_repo(f"https://huggingface.co/{expected}"), expected)
        self.assertEqual(models.parse_repo(f"{expected}.git"), expected)
        for bad in ("", "model", "too/many/parts", "a/b c", "../etc/passwd"):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                models.parse_repo(bad)

    def test_file_list_reads_names_and_sizes(self):
        payload = {"siblings": [
            {"rfilename": "z-tokens.txt", "size": 12},
            {"rfilename": "a-encoder.int8.onnx", "size": 100},
            {"rfilename": "folder/"},
            {"rfilename": "no-size.onnx"},
        ]}
        files = models.parse_repo_files(payload)
        self.assertEqual([item.name for item in files],
                         ["a-encoder.int8.onnx", "no-size.onnx", "z-tokens.txt"])
        self.assertEqual(files[0].size, 100)
        self.assertEqual(files[1].size, 0)
        with self.assertRaises(ValueError):
            models.parse_repo_files({"unexpected": True})

    def test_fetch_translates_private_repos_to_plain_words(self):
        def denied(_url, timeout=None):
            from urllib.error import HTTPError
            raise HTTPError("url", 404, "not found", {}, None)

        with self.assertRaisesRegex(ValueError, "private, gated or missing"):
            models.fetch_repo_files("someone/private", opener=denied)

        def ok(url, timeout=None):
            self.assertIn("blobs=true", url)
            return FakeResponse(json.dumps({"siblings": [
                {"rfilename": "tiny-tokens.txt", "size": 3}]}).encode())

        self.assertEqual(models.fetch_repo_files("someone/public", opener=ok)[0].size, 3)

    def test_sherpa_files_rejects_a_partial_set(self):
        with self.assertRaisesRegex(ValueError, "one encoder"):
            models.sherpa_files(("encoder.onnx", "tokens.txt"))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.repo = "someone/sherpa-onnx-model"
        self.folder = models.repo_dir(self.repo)
        self.names = ("encoder.int8.onnx", "decoder.int8.onnx", "tokens.txt")
        self.calls = []

    def opener(self, _url, timeout=None):
        self.calls.append(_url)
        return FakeResponse(b"model bytes")

    def test_download_streams_reports_progress_and_skips_installed_files(self):
        progress = []
        dest = models.download_files(self.repo, self.names, self.folder,
                                     on_progress=lambda f, name: progress.append(f),
                                     opener=self.opener)
        for name in self.names:
            self.assertEqual((dest / name).read_bytes(), b"model bytes")
        self.assertEqual(len(self.calls), 3)
        self.assertGreaterEqual(len(progress), 3)
        self.assertAlmostEqual(progress[-1], 1.0)
        self.assertTrue(models.is_installed(self.repo, self.names))

        # A second pass must not touch the network or the files again.
        models.download_files(self.repo, self.names, dest, opener=self.opener)
        self.assertEqual(len(self.calls), 3)

    def test_failed_download_leaves_no_partial_file(self):
        def broken(_url, timeout=None):
            return FakeResponse(b"")

        with self.assertRaises(ValueError):
            models.download_files(self.repo, ("encoder.onnx",), self.folder, opener=broken)
        self.assertFalse((self.folder / "encoder.onnx.part").exists())
        self.assertFalse(models.is_installed(self.repo, ("encoder.onnx",)))

    def test_repo_paths_stay_inside_the_model_folder(self):
        path = models.local_path(self.repo, "../escape.txt")
        self.assertEqual(path.parent, models.repo_dir(self.repo))
        self.assertEqual(path.name, "escape.txt")


class DownloadManagerTests(unittest.TestCase):
    """The worker is headless: no GTK, no view, no GLib main loop needed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dest = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def opener(_url, timeout=None):
        return FakeResponse(b"x" * 2048)

    @staticmethod
    def wait_for(manager, seconds=2):
        deadline = time.monotonic() + seconds
        while manager.busy and time.monotonic() < deadline:
            time.sleep(0.01)

    def test_control_pauses_resumes_and_cancels(self):
        control = downloads.DownloadControl()
        control.pause()
        finished = []

        def waiter():
            control.check()
            finished.append(True)

        thread = threading.Thread(target=waiter, daemon=True)
        thread.start()
        time.sleep(0.05)
        self.assertTrue(control.paused)
        self.assertFalse(finished)
        control.resume()
        thread.join(1)
        self.assertEqual(finished, [True])
        control.cancel()
        with self.assertRaises(downloads.DownloadCancelled):
            control.check()

    def test_manager_reports_done_and_writes_files(self):
        states, progress = [], []
        manager = downloads.DownloadManager()
        self.assertTrue(manager.start(
            "someone/model", ("a.onnx", "b.txt"), self.dest,
            on_progress=lambda fraction, name: progress.append(fraction),
            on_state=lambda state, message: states.append(state),
            opener=self.opener,
        ))
        self.wait_for(manager)
        self.assertEqual(manager.state, "done")
        self.assertEqual(states[0], "downloading")
        self.assertEqual(states[-1], "done")
        self.assertEqual(progress[-1], 1.0)
        self.assertTrue((self.dest / "a.onnx").is_file())
        self.assertTrue((self.dest / "b.txt").is_file())

    def test_cancel_leaves_no_partial_file(self):
        gate = threading.Event()

        class Gated(FakeResponse):
            def read(self, amount=-1):
                gate.wait(1)
                return super().read(amount)

        states = []
        manager = downloads.DownloadManager()
        self.assertTrue(manager.start(
            "someone/model", ("a.onnx",), self.dest,
            opener=lambda _url, timeout=None: Gated(b"bytes"),
            on_state=lambda state, message: states.append(state),
        ))
        time.sleep(0.05)
        self.assertTrue(manager.cancel())
        gate.set()
        self.wait_for(manager)
        self.assertEqual(manager.state, "cancelled")
        self.assertEqual(states[-1], "cancelled")
        self.assertFalse((self.dest / "a.onnx").exists())
        self.assertFalse((self.dest / "a.onnx.part").exists())

    def test_work_finishes_while_nobody_is_watching_the_page(self):
        # A navigation change only swaps the visible stack child; the view and
        # its manager stay alive, so the worker must not need an observer.
        manager = downloads.DownloadManager()
        self.assertTrue(manager.start("someone/model", ("a.onnx",), self.dest,
                                      opener=self.opener))
        other = downloads.DownloadManager()
        self.assertTrue(other.start("someone/other", ("b.txt",),
                                    self.dest / "other", opener=self.opener))
        self.wait_for(manager)
        self.wait_for(other)
        self.assertEqual(manager.state, "done")
        self.assertEqual(other.state, "done")
        self.assertTrue((self.dest / "a.onnx").is_file())
        self.assertTrue((self.dest / "other" / "b.txt").is_file())

    def test_installed_size_and_remove_model(self):
        repo = "someone/model"
        previous = os.environ.get("SPITCH_MODEL_DIR")
        os.environ["SPITCH_MODEL_DIR"] = self.tmp.name
        try:
            folder = models.repo_dir(repo)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "a.onnx").write_bytes(b"abc")
            (folder / "b.onnx.part").write_bytes(b"d")
            self.assertEqual(downloads.installed_size(repo, ("a.onnx", "b.onnx")), 3)
            removed = downloads.remove_model(repo, ("a.onnx", "b.onnx"))
            self.assertIn("a.onnx", removed)
            self.assertIn("b.onnx.part", removed)
            self.assertFalse((folder / "a.onnx").exists())
            self.assertFalse((folder / "b.onnx.part").exists())
        finally:
            if previous is None:
                os.environ.pop("SPITCH_MODEL_DIR", None)
            else:
                os.environ["SPITCH_MODEL_DIR"] = previous


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "prefs.json"

    def test_defaults_and_round_trip(self):
        prefs = preferences.default_preferences()
        self.assertEqual(prefs.challenger, "whisper-tiny")
        self.assertEqual(prefs.languages, ("en",))
        prefs.challenger = "whisper-base"
        prefs.languages = ("en", "fr", "de")
        prefs.byo_repo = "someone/custom"
        prefs.byo_files = ("x-encoder.int8.onnx", "x-decoder.int8.onnx", "x-tokens.txt")
        preferences.save_preferences(prefs, self.path)
        loaded = preferences.load_preferences(self.path)
        self.assertEqual(loaded, prefs)

    def test_bad_or_old_files_fall_back_honestly(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(preferences.load_preferences(self.path),
                         preferences.default_preferences())
        self.path.write_text(json.dumps({"challenger": "unknown-model",
                                         "languages": []}), encoding="utf-8")
        loaded = preferences.load_preferences(self.path)
        self.assertEqual(loaded.challenger, "whisper-tiny")
        self.assertEqual(loaded.languages, ("en",))

    def test_custom_needs_all_three_files(self):
        self.path.write_text(json.dumps({"challenger": "custom", "byo_repo": "a/b",
                                         "byo_files": ["only-tokens.txt"]}), encoding="utf-8")
        self.assertEqual(preferences.load_preferences(self.path).challenger, "whisper-tiny")


class InferenceTests(unittest.TestCase):
    def test_default_model_is_a_sherpa_repo_and_reports_its_state(self):
        self.assertEqual(inference.DEFAULT_MODEL, models.CURATED[0].repo)
        status = inference.Recognizer().status()
        self.assertIsInstance(status, str)
        self.assertTrue(status)

    def test_selected_challenger_resolves_to_three_local_files(self):
        tiny = models.CURATED[0]
        engine = inference.Recognizer(tiny.repo, files=models.files_for(tiny), label=tiny.name)
        encoder, decoder, tokens = engine.paths()
        self.assertEqual(encoder, models.local_path(tiny.repo, tiny.variants["int8"][0]))
        self.assertEqual(decoder.name, "tiny-decoder.int8.onnx")
        self.assertEqual(tokens.name, "tiny-tokens.txt")

    def _wav(self, values):
        path = Path(tempfile.mkdtemp()) / "sentence.wav"
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(array.array("h", values).tobytes())
        return path

    def test_silence_is_refused_before_any_model_loads(self):
        silent = self._wav([0] * 1600)
        self.assertEqual(inference.audio_level([0.0] * 100), 0.0)
        self.assertLess(inference.audio_level([0.001] * 100), inference.SILENCE_RMS)
        with self.assertRaisesRegex(inference.SilentRecording, "speak a little louder"):
            inference.transcribe(silent)

    def test_a_voice_level_recording_passes_the_silence_check(self):
        spoken = self._wav([4000, -4000] * 800)
        self.assertGreater(inference.audio_level([0.12] * 100), inference.SILENCE_RMS)
        # No sherpa runtime here: the honest failure is about the engine,
        # which proves the silence guard did not reject the recording.
        with self.assertRaisesRegex(RuntimeError, "speech extras"):
            inference.transcribe(spoken)

    def test_non_whisper_families_resolve_their_own_files(self):
        moonshine = models.challenger_by_id("moonshine-tiny")
        engine = inference.Recognizer(moonshine.repo, files=models.files_for(moonshine),
                                      family=moonshine.family, language=moonshine.language)
        self.assertEqual(len(engine.paths()), 5)
        self.assertEqual(engine.paths()[0].name, "preprocess.onnx")
        self.assertEqual(engine.family, "moonshine")
        parakeet = models.challenger_by_id("parakeet-tdt-0.6b")
        pe = inference.Recognizer(parakeet.repo, files=models.files_for(parakeet),
                                  family=parakeet.family, language=parakeet.language)
        self.assertEqual(len(pe.paths()), 4)
        self.assertEqual(pe.paths()[2].name, "joiner.int8.onnx")

    def test_whisper_language_is_auto_for_multilingual_and_en_for_distil(self):
        tiny = inference.Recognizer(models.CURATED[0].repo)
        distil = inference.Recognizer(models.CURATED[3].repo,
                                      files=models.files_for(models.CURATED[3]),
                                      language=models.CURATED[3].language)
        self.assertEqual(tiny.language, "")
        self.assertEqual(distil.language, "en")

    def test_wav_samples_are_floats_for_sherpa_onnx(self):
        path = Path(tempfile.mkdtemp()) / "sentence.wav"
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(16000)
            handle.writeframes(array.array("h", [0, 1000, -1000]).tobytes())
        rate, samples = inference._samples(path)
        self.assertEqual(rate, 16000)
        self.assertEqual(len(samples), 3)
        self.assertAlmostEqual(samples[1], 1000 / 32768)


if __name__ == "__main__":
    unittest.main(verbosity=2)
