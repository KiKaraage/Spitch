# Spitch handoff — 2026-11-24

This file is the single place to pick up the project: state, plan, open decisions and the inference-engine comparison. Scratch work and benchmark data stay in `.playground/local/`. Decisions that are settled live in `.playground/knowledge/`; Playground-owned `now.md`, `journal.md`, `channel.md` and the `index.md` files regenerate themselves and have not been kept current here.

## Where things stand

Done and committed (checks green, 136 tests):

| commit | what |
|---|---|
| `efbc030` → `933d98f` | 20 TOML sentence banks, pure `RoundEngine`, round-aware storage, juno discipline layer, contract tests |
| `d34fd16`, `064378f` | `t-5r8qd`: five-sentence play loop, 1-of-5 tally, misheard-word underlining, coaching, 60s countdown with no pause, auto-return Home |
| `e6f0225`, `8e80d19` | `t-h8j4w`: Records page with every attempt, per-level bests, day streak and 7-day average on Home |
| `47f10a0` | `t-c3v7b`, `t-4v0aa`: Settings with five sherpa-onnx challengers, BYO ONNX file downloads and progress, language checkboxes, saved preferences; play uses the chosen languages and challenger |
| `f0c4edb` | Flatpak: install sherpa-onnx 2.0.3, network and microphone grants, install all app modules; `run` can launch the source checkout directly like Juno |
| `f1d3e63` | `t-vw80e`, `t-9w2kx`: fixed-level silence guard, Moonshine tiny and Parakeet 0.6B challengers, clip replay with `VoiceClip`, past-tense round toasts, 720px Home clamp on tablets |
| `bbc9ba6` → `b8c6d1e` | `t-6t9hd`: Juno-style Flatpak manifest and launcher parity, build stamp generator, packaging docs |
| `f4f1fb3` → `1e8ae34` | `t-8c4vn`: four Luma/GTK skills copied from Juno, with an audit note |
| `ad02dbf` → `7a5b357` | `t-9k2rf`: challenger chooser extracted into a modal dialog; Settings opens it from a button |
| `a6bf202` → `3979ced` | `t-3b7qm`: first-run onboarding, persisted done flag and replay from Settings |
| `1ceabf5` | ignore the generated build stamp |
| `da6304f` | `a11y`: report checkbox states as integers in Settings and the dialog |
| `accd800` | `skills`: record the accessible-state type pitfall |
| `9bdd155` → `74fe9fb` | real Flatpak build, offline pinned wheels, installed build stamp and XDG data paths in the installed copy |

`README.md` was already untracked before this work and is left that way.

Research done since those commits, with no production code changed: `t-b3nch` benchmarked the inference engines and is closed (74 tests still pass). Its table, caveats and addenda are in `.playground/local/bench/RESULTS.md`, with raw numbers in `results.jsonl` and artifact sources in `manifest.json`. The curated model decision is filed in `.playground/knowledge/challenger-model-lineup.md`.

Next:

| task | state | note |
|---|---|---|
| — | — | No task is waiting or blocked. The 25 November tasks (`t-6t9hd`, `t-8c4vn`, `t-9k2rf`, `t-3b7qm`) are all done and committed. |

One open content question: Ki asked for the benchmarked `parakeet-ctc-0.6b-ONNX`. There is no sherpa-onnx conversion of that CTC model, so the catalogue ships the sherpa TDT 0.6B v2 int8 conversion instead. If Ki wants the exact CTC model, it needs a second ONNX Runtime engine and a tokens file. Confirm or swap before publishing. Settings has no player-facing difficulty setting by Ki's decision — levels unlock progressively.

## How to run and check

- Run directly: `./run` (source checkout, Juno-style local LumaUI kit; no Flatpak). Installed: `run` uses the Flatpak copy and `/app/lib/spitch-deps`.
- Check: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v`
- Preview screenshots come back blank here. Verify structure headlessly with `xvfb-run -a dbus-run-session` plus `LD_LIBRARY_PATH` and `GI_TYPELIB_PATH` pointing at the Luma build dirs and `PYTHONPATH=/var/home/ki/repo/luma/src/luma-platform/appkit`. Construct the window inside `GLib.idle_add` before `app.run()`. Keep the probe under `.playground/local/` and delete it after. The harness pins the window at 1366px, so width-dependent runtime checks cannot be driven; the 600sp breakpoint is covered by the static test.

## Settled decisions

From `.playground/knowledge/game-content-and-settings-decisions.md`: bundled sentences, every attempt kept, several languages active at once, no player-facing sentence-length setting, 60s recording cap, both bundled and custom models, 3–5 progressively unlocking levels, one TOML file per language.

On 24 November Ki settled that **sherpa-onnx is the only inference engine**, for both bundled and brought models. Seven curated challengers are now listed: `whisper-tiny` (default), `whisper-base`, `whisper-small`, `distil-small.en`, `distil-medium.en`, `moonshine-tiny` and `parakeet-tdt-0.6b`. Tiny/base/small are multilingual; the others are English only. BYO must supply a supported sherpa file set (one encoder/decoder/tokens for Whisper, the matching roles for the other families). CTranslate2, GGUF and the old `transformers`/`optimum` path are out for this version. sherpa-onnx 2.0.3 is now a Flatpak module, but has not been built here, so live transcription remains unverified; the app says so rather than faking it. Settings details are in `.playground/knowledge/settings-page-and-preferences.md`.

Ki's later answers are in `.playground/knowledge/runtime-and-verification-decisions.md`: add the runtime to the Flatpak (done), a fixed silence level with a "speak louder" message (done), one multilingual model is fine for now, a lightweight laptop CPU is the baseline across desktop/mobile/Raspberry Pi, and OpenCode takes `t-vw80e` then `t-9w2kx` (both done). Luma's GStreamer/PipeWire stack is enough for WAV capture and playback; no ffmpeg extension is needed. From `.playground/knowledge/challenger-model-lineup.md`: quantization stays hidden behind a device-capability resolver; BYO takes a HF `username/repo` and a user-chosen file list. Measured details are in `.playground/local/bench/RESULTS.md`, distil compatibility in `distil-probe.md`.

## Inference engines: ONNX, GGUF and the alternatives

### First, the terms

ONNX and GGUF are not rivals of the same kind. **ONNX** is a model format; **ONNX Runtime** is the engine that runs it. **GGUF** is a quantized single-file format from the llama.cpp family; Whisper in `whisper.cpp` actually uses its older **ggml `.bin`** format, though people often say "GGUF" loosely. A GGUF file cannot be loaded by ONNX Runtime and an ONNX model cannot be loaded by whisper.cpp. The real choice is *engine + model catalogue*, not file suffix.

Current Spitch uses ONNX Runtime through `transformers` + `optimum[onnxruntime]`, model `Xenova/whisper-tiny.en`, with `requirements-speech.txt` pulling `onnxruntime`, `transformers`, `optimum`, `soundfile`, `librosa`.

### The options

| Engine | Model source | Runtime footprint | CPU speed (small model) | Fit for Spitch |
|---|---|---|---|---|
| **ONNX Runtime** (current) | Hugging Face ids via `optimum` | Heavy in a Flatpak: `transformers`, tokenizers, numpy, librosa, soundfile; model split across encoder/decoder/tokenizer files | Slower than whisper.cpp at matched precision | Best for arbitrary "bring your own Hugging Face model" |
| **whisper.cpp** (ggml, often called GGUF) | `ggerganov/whisper.cpp` ggml bins; GGUF Whisper exists but is third-party | Tiny C/C++ library, no Python deps, one file per model; tiny 75 MiB / ~273 MB RAM, base 142 MiB / ~388 MB | 13 min audio in 2m05s fp32 (8-thread i7), ~1 GB RAM | Best for a small curated catalogue and a lean Flatpak |
| **sherpa-onnx** | Zipformer / Paraformer / Whisper-ONNX, mostly k2-fsa repos | C++ library using ONNX Runtime internally, int8 models of tens of MB, 12 bindings incl. Python and C | Streaming and non-streaming, designed for embedded; already used by GTK4 Linux voice apps | Best middle ground: light, multilingual, Python-friendly, but not HF ids |
| **faster-whisper** (CTranslate2) | `Systran/*` CTranslate2 conversions of HF Whisper | Native engine with Python wrapper; PyAV bundles FFmpeg; wheel is sizeable | 13 min small int8 in 1m42s / 1.5 GB RAM; fp32 2m37s | Easy speed win over current ONNX path without leaving Python |
| **candle / transcribe.cpp** | GGUF Whisper conversions | Rust engines, small, GGUF-native | Competitive, newer and less mature | Interesting if GGUF is a hard requirement |
| **Vosk** | Kaldi models | Very small, streaming, offline | Fast, lower accuracy on arbitrary sentences | Weak for full-sentence clarity scoring |
| **TFLite / NCNN / MNN / WebGPU** | various | viable but no turnkey Whisper path | n/a | Not worth the work here; CoreML/ANE is Apple-only |

That table is background from the projects' own docs. Local measurements are in the next section. Whisper weights are the same underneath all Whisper engines; differences come from quantization, kernels and tokenization, so the real decision is latency, download size and model sourcing.

### Measured recommendation (24 November 2026, `t-b3nch`)

Full table, method, caveats and files are in `.playground/local/bench/RESULTS.md`; 44 rows of numbers are in `results.jsonl`, and the knowledge note `inference-engine-choice.md` carries the headline figures.

1. Ki settled on **whisper-tiny as the default model**. For the curated default, sherpa-onnx int8 multilingual tiny was fastest at sentence length (1.22 s for 4.5 s, 6.75 s for 14 s, 9.84 s for 56 s) with 250-370 MB RAM. transcribe.cpp GGUF is the lower-memory alternative (195-205 MB, 70-110 ms mmap load) but took 3.29 s on the short sentence.
2. **Curated options** are tiny, base, small, distil-small.en and distil-medium.en; base and small were not benchmarked. Distil loads and transcribes correctly but is slow here: distil-small 8-16 s and distil-medium 56-58 s on the probe clips. They stay as selectable options with honest hints, never defaults.
3. **BYO stays on the existing ONNX/transformers path** so it can accept a Hugging Face `username/repo`, with the user picking files from the repo's file list and the app inferring the engine from them.
4. **Hidden quant**: `int8`/`q8_0` on CPU, `f16` only on a device reporting 16-bit storage. This is why the broken moonshine int8 export and the NaN-producing parakeet q4f16 export were not used.
5. **Extra models measured later**: moonshine-tiny f32 was the fastest pair here (444 ms on 4.5 s, 6.66 s on 56 s, 405-650 MB RAM, English only); parakeet-ctc-0.6b int8 was 3.06 s and 39.5 s with 738 MB-1.03 GB RAM. Neither is in the shipped lineup.
6. Start with **one multilingual model** for the 20 languages; per-language fine-tunes are unmeasured. Both distil models and both extra ONNX models are English only.
7. Reject near-silent recordings before scoring: sherpa-onnx hallucinated repeated "h" tokens and transcribe.cpp said "you" on 5 s of silence. Moonshine and parakeet returned nothing, which is the behaviour to aim for.

### Status of the earlier open questions

1. BYO is a Hugging Face id and now uses the same sherpa-onnx engine as the curated list, with a supported file set instead of engine inference. Superseded by Ki's 24 November runtime decision.
2. One multilingual model versus per-language: one multilingual model at tiny/base/small; distil, Moonshine and Parakeet are English-only. Ki confirmed no non-English check is needed before release.
3. Post-Speak latency: baseline is a lightweight laptop CPU for desktop, mobile and Raspberry Pi; tiny clears 5 s here, the distil models do not. Bigger models are labelled options, not defaults.
4. Native library in the Flatpak: settled — sherpa-onnx 2.0.3 is installed as a Flatpak module in commit `f0c4edb`, with network and pulseaudio grants. The build itself has not been run on this machine.
5. Silence: fixed RMS guard added; quiet recordings get a "speak a little louder" message and are never scored.
6. Open: Ki asked for the benchmarked parakeet CTC 0.6B ONNX model; the catalogue ships sherpa's Parakeet TDT 0.6B v2 int8 instead because CTC has no sherpa conversion.

## Verification habits

- Prove UI changes headlessly; screenshots are blank here. Xvfb probes checked Settings (seven challenger rows, 20 language rows, installed-model selection without a second download, BYO file toggling, Back), the 720px Home clamp and clip replay. The direct `./run` launcher was also started under Xvfb.
- Keep round/scoring/storage logic GTK-free and unit-tested.
- Use LumaUI parts only, `@luma_*` tokens and `TypeLabel` roles; label live/demo/loading states honestly and never invent a score or fake the evidence file.
- Commit atomically by explicit path, with both check commands green before each commit.
- Keep benchmark scratch and caches under `.playground/local/bench/`, keep scripts/manifest/results, and delete downloaded models, generated WAVs and uv/cargo caches when done; disk is tight (about 4.3 GB free).

## Next session (copy-ready) - 2026-11-25

All four tasks from Ki's long-running session are done and committed. What changed:

- `t-9k2rf`: the "Choose your challenger" screen is no longer inlined in Settings. `src/challenger.py` owns it as a composed Luma `Card` presented through `LayerHost.window_host(where).present_modal(...)`, because LumaUI 0.1 has no general content-dialog part. Public API: `ChallengerDialog.ask(where, host, on_close=None)` and `dialog.close()`. Settings now has a labelled button and an honest "Current challenger" line. Selection still never downloads; Download, Pause/Resume, Cancel, delete and BYO all work from the dialog.
- `t-3b7qm`: `src/onboarding.py` is the first page when `load_preferences().onboarding_done` is False. It opens the same challenger dialog, shows the real chosen/downloaded state, and completes only from "Start playing", which saves the flag and resets the trail to Home. Onboarding is a stack page, never a `Place`, so Back cannot return to it. Settings has a "Replay setup" button. The flag defaults False for existing save files; replay is explicit wording.
- `t-6t9hd`: JSON and YAML manifests agree and install `run`, `src/*.py`, `game/*.py`, `data/sentences/*.toml`, desktop, metainfo and icon. `finish-args` follow Juno where relevant, with no host helper or D-Bus grant. `tools/write_build_info.py` generates a stamp in both manifest builds and in `run` for source checkouts; `tools/_build_info_generated.py` is gitignored. See `docs/flatpak.md`.
- `t-8c4vn`: added `luma-runtime-api-check`, `gtk-column-alignment`, `ffmpeg-ui-pixel-check` and `spitch-widget-logic-check`. Eighteen Juno-specific skills were deliberately skipped; reasons are in `.playground/knowledge/skills-audit.md`.

Checks are green: `/usr/bin/python3 -m py_compile src/*.py` and `/usr/bin/python3 -m unittest discover -s tests -v` (136 tests). Headless GTK probes passed at 360, 500 and 1024 px for both the dialog and onboarding; probe scripts were deleted. A launcher smoke test under `xvfb-run -a dbus-run-session -- ./run` with a scratch `SPITCH_PREFS_FILE` showed no traceback and no `g_value_get_int` warning after the checkbox-state fix.

The Flatpak was built, installed and launched for real: `flatpak run --filesystem=home org.flatpak.Builder --user --force-clean --install .playground/local/flatpak-build flatpak/com.spitch.Spitch.json` succeeded with Builder 1.4.12 and Luma SDK 44, and `flatpak run com.spitch.Spitch` started under Xvfb with no traceback. `flatpak-builder` is available here as the Flatpak app `org.flatpak.Builder`, not as a host binary. Build commands have no network, so the two sherpa-onnx wheels are pinned hashed manifest sources installed with pip `--no-index --find-links=.`. Live speech, model downloads, phone presentation and the native conformance lanes remain untested; the evidence file stays unclaimed.

Next, in priority order:

1. If Ki wants the build stamp visible, add a reader under `src/` and a small About dialog that imports it; today the stamp is generated and installed but no screen consumes it.
2. If a download is dismissed mid-flight and the dialog reopened, the shared `DownloadManager` sends progress to the old card. Consider handing callbacks to the visible card before shipping that path.
3. The parakeet CTC 0.6B question in the settled decisions above is still open.

Keep commits atomic by explicit path, with both check commands green before each commit. `.playground/` data is gitignored and stays local. `README.md` was already untracked before this work and was left alone.
