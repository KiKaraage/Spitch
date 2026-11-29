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

## Next session (copy-ready) - 2026-11-25, play feedback

`t-3r8c7` is done. The play page's listening state now has ten vertical GTK
`LevelBar`s driven by a GStreamer `level` element in the recording pipeline. A
`SilenceWatch` ends the sentence after voice above `VOICE_DB` (-40 dB) followed
by 2 seconds below `QUIET_DB` (-50 dB); a Done button ends it on demand. Both
paths run the existing real transcribe-and-score flow. The Preview-only
"Simulate (no mic)" path moves the same bars with a fixed, labelled simulated
pattern and scores real fake words.

Two packaging traps are recorded in `.agents/skills/gstreamer-live-level/`:
the capture loop must use `GLib.MainContext.get_thread_default()` or the bus
watch never fires, and the WAV cap must pin `format=S16LE` or `wavenc` writes
float PCM that the transcriber cannot read.

Check: `/usr/bin/python3 -m py_compile src/*.py tests/*.py` and
`/usr/bin/python3 -m unittest tests.test_play_audio -v` pass (13 tests). Three
throwaway GTK/GStreamer probes passed with a synthetic source: bars follow a
level, Done ends a WAV early, and a level-driven finish ends it too. They were
deleted afterwards. The full suite still reports the 18 failures/errors from
t-2r7ck's in-progress onboarding/challenger refactor; none touch play or speech.

Next: tune `VOICE_DB`/`QUIET_DB` against a real microphone, since this machine
has none. Do not touch `tests/test_scaffold.py`, `src/models.py`,
`src/challenger.py`, `src/onboarding.py`, `src/settings.py` or `src/ui.py`
until t-2r7ck lands.

## Next session (copy-ready) - 2026-11-25, two-step onboarding

`t-2r7ck` is done. The "Welcome to Spitch" card and the overloaded
`ChallengerDialog` modal are gone. `src/onboarding.py` now has a decorative
hero above a two-step lower area: step 1 hosts `ChallengerFlow` and step 2 is
`Ready to play`. The step indicator follows `is_installed()`, not page visits,
and step 2 opens only once a challenger is installed. The hero's click-outside,
Escape and the flow's ✕/Close all discard a pending choice; only "Download &
use" (preset) or "Download selected files" (custom) writes preferences.

`src/challenger.py` now owns `ChallengerFlow`, `DownloadStates` and
`CustomChallengerView`. There is one scroller in the flow, with the header and
footer outside it, so there are no nested viewports and no heading that content
scrolls under. Preset and custom paths share the same downloading / success /
error states. Retry and Back are real actions from an error; cancelling a
download asks for confirmation and removes partial files. Model rows are a
Luma `ChoiceList` radio and sublabel plus one sentence and one optional
"Downloaded" glyph in an accessible wrapper. `models.size_label()` is now just
"103 MB", and `models.sublabel()` / `installed_label()` keep one size string.

Settings swaps its content for the same inline flow; Close returns to Settings
without saving. `src/models.py` lost the unused `hint` field and its descriptions
are one sentence each. Two knowledge notes were superseded:
`challenger-dialog-pattern.md` → `challenger-inline-flow.md` and
`onboarding-first-run.md` → `onboarding-two-steps.md`.

Checks: `/usr/bin/python3 -m py_compile src/*.py` and
`/usr/bin/python3 -m unittest discover -s tests -v` pass (158 tests, one
skipped). A throwaway GTK probe in `.playground/local/onboarding_probe.py`
verified discard, commit, unlock, error Retry/Back, custom loading/empty/error,
row anatomy and geometry at 360x294, 500x800 and 1024x768; it has been deleted.
The GTK harness still prints a natural-height warning at the minimum window
height, but allocations keep header, scroller and footer separate and reachable.

The earlier note above about 18 failures from "t-2r7ck's in-progress refactor"
is stale: this task landed and the whole suite is green again. Play/speech work
from the parallel task is untouched by this change.

## Next session (copy-ready) - 2026-11-26, About card and demo routes

Ki asked for three things; after a clarifying round, two were built and one was
dropped:

1. **`t-7qv3m`, About**: Juno-style modal `Card` opened from the app menu only
   (`app.about` command). `src/about.py` composes one Luma `Inset` inside one
   `Card` and no plain `Gtk.Box`; `src/build_info.py` reads the generated stamp
   from `/app/share/com.spitch.Spitch` in the Flatpak or `tools/` in a source
   checkout. Version first, then `Built <timestamp>` and `Commit <short hash>`
   as separate captions below it. This closes old item 1 in the earlier Next
   list. The version constant mirrors `luma-app.toml` because the manifest does
   not install that file.
2. **`t-4m8wd`, demo mode**: `SPITCH_DEMO=<screen>` at launch routes to 13 named
   screens (`about`, `home`, `records`, `settings`, `settings-challenger`,
   `onboarding`, `onboarding-choose`, `onboarding-ready`, `play`,
   `play-listening`, `play-feedback`, `play-summary`, `play-error`). `src/demo.py`
   isolates scores/preferences under `.playground/local/demo/session/` and the
   window subtitle names the screen. `PlayView.set_result(..., save=False)` lets
   feedback and summary show real scorer output on simulated words without
   saving an attempt; the state is labelled "Heard (demo)".
3. **Restart onboarding: dropped.** Ki had not seen that Settings already has
   "Replay setup", and chose to skip a second option. Do not add one without
   asking again.

Checks: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` and
`/usr/bin/python3 -m unittest discover -s tests -v` pass (174 tests, one
skipped). A throwaway GTK probe under Xvfb + a private `dbus-run-session`
opened all 13 screens, checking the visible stack child and state, the About
card's six text lines, and that demo feedback wrote no scores; it was deleted.
`docs/flatpak.md` now describes the reader.

Nothing was committed: the tree already held uncommitted play/speech work from
the earlier level-meter task (`src/play.py`, `src/speech.py`,
`tests/test_play_audio.py`), and this change also touches `src/play.py`, so a
whole-path commit would have swept that work in. Stage by explicit hunk if a
commit is wanted. The Flatpak was rebuilt and installed afterwards at Ki's
request; see the channel log for the result.

## Next session (copy-ready) - 2026-11-26, Juno-style About card

Ki asked to replicate Juno's About dialog layout and format, and to change the
description to "Challenge your speech against transcribing models" in the
dialog and the metadata. Done in `t-4k9ws`:

1. `src/about.py` now follows Juno's card exactly: quiet right-aligned
   `IconOnlyButton("x", "Close")` at the top, 16px, the 64px icon / `title-1`
   name / muted `body` developer / 8px / a small clickable version button,
   24px, the `body` description and muted `caption` local build date, 16px.
   Plain `Gtk.Box` columns are deliberate here, matching Juno, not a Luma part
   look-alike. The version button copies `0.1.0 (<short commit>)` using the new
   `src/clipboard.py` and shows a "Version copied" toast.
2. `src/build_info.py` gained `local_build_date()` (UTC stamp to the user's
   zone) and `display_version()` now includes the commit. The description is
   in `src/about.py`, the AppStream summary and the desktop `Comment`.

Checks: `py_compile src/*.py game/*.py tests/*.py` is clean; the seven About
tests pass. The full suite has one unrelated failure from the uncommitted
`src/models.py` label-capitalisation work (`Whisper Tiny` vs the test's
`Whisper tiny`), which belongs to another task and was left untouched. A
headless GTK probe confirmed the card's child order, spacings and text;
screenshots are blank here, so that was structure, not pixels. The probe was
deleted. The Flatpak was not rebuilt for this change.

## Next session (copy-ready) - 2026-11-26, modal chooser and centred Welcome

`t-5k8d2` (done, commits `2dfd0c6`, `93c8d9e`) moves the shared "Choose your
challenger" flow back into a modal and rebuilds first-run setup:

1. `src/challenger.py`'s `ChallengerFlow` presents a `Card` + `lumaui-dialog`
   through `LayerHost.window_host(opener).present_modal(...)`. It owns a
   `set_body` / `push` / `pop` / `replace_top` stack: `choose` is the root,
   `custom` and `progress` are pushed. One scroller, fixed footer, Back and
   title follow depth. `should_pop(depth)` is the pure Esc rule; `_discard`
   saves nothing and starts no job. Back/Esc on a running job goes through
   `_confirm_cancel`, which quiet-closes the card and re-presents it after the
   answer. Only `on_installed` / `on_continue` can finish setup.
2. `src/onboarding.py` is one centred `Adw.Clamp(maximum_size=520,
   tightening_threshold=520)`: app logo, "Welcome to Spitch" heading, body,
   chooser button. No step captions and no skip link. Ready says setup is
   complete and Finish goes Home; "Finish setup" uses the verified `check`
   icon and stays insensitive until files are installed.
3. `src/settings.py` opens the same modal from its chooser button; it no
   longer hosts the flow on a page stack.
4. `src/ui.py::hero_art()` now returns only a `SoundPattern` widget: a static,
   radially faded dot field in the `luma_accent` token, painted behind text.
   `svg_image()` stays for the play page.
5. Tests inverted/added in `tests/test_challenger.py`, `tests/test_scaffold.py`
   and `tests/test_demo.py`. Knowledge: `challenger-modal-and-welcome-setup.md`,
   `onboarding-background-pattern.md`, `gtk-capture-controller-order.md`; two
   older notes marked superseded.

Checks: `py_compile src/*.py tests/*.py` clean; 178 tests with one unrelated
failure from the uncommitted `src/models.py` label-capitalisation work. A real
`xdotool key Escape` probe at 800x600 proved Esc pops 2 → 1 with the card still
open and a second Esc discards; a headless geometry probe found no clipped
Welcome controls at 360x294 or 1024x768, and both demo routes land on a visible
dialog. Both probes were deleted. Screenshots are blank here, so verification
was structural. Important: on GTK 4.24 the newest CAPTURE controller runs
first, so the depth-aware Esc controller must be added *after*
`present_modal()`, despite the task note suggesting before.

## Next session — 2026-11-26 (challenger modal layout, t-3c9v7)

Ki's three screenshot notes are done in `src/challenger.py`: the chooser list
gets a 16px top margin inside the scroller, the "Downloaded" check is a
vertically centred trailing badge on each row's right edge, and
`_fit_scroller()` shrinks the shared scroller to the progress page's own height
(restoring the list cap on return, and recomputing when the success/error text
changes). Tests in `tests/test_challenger.py` cover the contract; a lesson note
is `.playground/knowledge/shared-scroller-stack-keeps-tallest-page.md`.

Checks: `/usr/bin/python3 -m py_compile src/*.py` clean; 183 tests with the same
pre-existing `test_models.test_success_repeats_the_same_facts` failure from the
uncommitted `src/models.py` capitalisation work. Headless geometry at 1024px
and 360px: progress card 163px vs 526px/566px chooser, restored on Back; mark
flush with the row's right edge; list top margin 16px. Screenshots remain blank
here, so proof is geometry. Next: nothing required.

## Next session — 2026-11-26 (Home header width, t-6d4w9)

Ki's Home note is done: `src/home.py` wraps the "Let's play today!" heading and
Settings button in `head_clamp`, a second `Adw.Clamp` with the same defaults as
the content clamp. The 600sp breakpoint in `src/main.py` caps both at
`HOME_MAX_WIDTH` (720), so the header stops growing at the same x as the cards.
AGENTS.md now has a standing rule: after changing app code, the manifest or
shipped data, rebuild and reinstall the Flatpak with the command in
`docs/flatpak.md` and check it launches.

Commits: `75e6f36` (home), `d81f0bd` (docs rule). Checks: `py_compile src/*.py`
clean; 183 tests with the same pre-existing `test_models.test_success_repeats_the_same_facts`
failure from uncommitted `src/models.py` edits. Headless geometry at 1024px and
360px: header and content boxes share the same x and width, settings button and
first card share the same right edge; max sizes 720/4000. Screenshots are blank
here. Following the new rule, the Flatpak was rebuilt and reinstalled at
`d81f0bd` and stayed up for 15s under an isolated Xvfb/dbus session with no
traceback. `docs/flatpak.md` still names the earlier `dbda8e4` rebuild in its
build-status paragraph; it was left alone because it carries uncommitted edits
from other work. Next: nothing required.

## Next session — 2026-11-29 (page-sequence evidence, t-4m9qf)

Everything actionable in the three-viewport evidence report is now in the app.
Home's header and scrolled content and Records' history carry the 720 cap
directly, so no breakpoint is needed for width; `main.py` keeps the 600sp
breakpoint only for the play panes. `scoring.normalize()` keeps Unicode letters,
so Arabic and every other non-Latin round can score instead of collapsing to
empty. The play meter says "Mic level · quiet/speaking/loud" in words while the
bars are presentation, demo keeps its "(simulated)" caption, and a low-score
summary now says "Keep going. Every round is practice...".

Ki chose candidate 05 with the arcs mirrored on both sides. The shipped mark is
`data/spitch-mic.svg`, drawn by `ui.svg_art`/`ui.VectorArt` at a 288px raster for
a 96px widget, so it is sharp and has no bounding disc or tile. The other 19
explorations and the chosen one stay in `.playground/local/mic-proposals/`.

Checks: py_compile clean, 187 unit tests OK (one skip). `.playground/local/fix_probe.py`
at 390/760/1200px reports render nodes, Home header/content 324/680/680px,
Records 292/662/688px, mic 96px with a 288px texture, a 3-step GTK Tab focus
chain and a 24-node accessible-tree sample. `.playground/local/capture_pixels.sh`
produced real Xvfb PNGs; the cards keep their rings and the mic is crisp. The
Flatpak was rebuilt, installed and launched plain and with `SPITCH_DEMO=play`,
with no traceback.

The only finding left is upstream: Luma 0.1's `ChoiceList` passes an enum where
GTK wants an int for `CHECKED`, so the `g_value_get_int` warnings remain in both
the local kit and the runtime. Spitch's own checkbox rows already pass `int`.
Next: nothing required, unless Ki wants those warnings raised with Luma.

## Next session — 2026-11-29 (play page fits a phone, follow-up to t-4m9qf)

Ki's screenshot showed the play page cropped at the bottom: at 390x760 the two
homogeneous panes requested 760px inside a 614px viewport, and the Speak button
was cut off. The prompt's "Read this out loud" and sentence were pinned to the
top-left of their card.

`src/play.py` now sizes a phone's panes 40:60 (prompt card height request 220px,
round card vexpanding) and restores equal halves through `_pane_shape` when the
600sp breakpoint makes them horizontal. `Gtk.Stack` is no longer vertically
homogeneous, so hidden states do not inflate the page; the mic is 72px, idle
spacing 10px, listening drops its duplicate heading and uses 40px bars, and the
result inset is 8px. The panes carry a 20px top inset, and `ui.centred_type()`
centres the prompt lines on both axes with a 16px inner inset.

Checks: py_compile clean, 187 tests OK (one skip). Headless measurement at
380x750: panes 582px in a 614px viewport; idle, listening, feedback and summary
all report `upper - page == 0` (no scroll); the prompt text box is centred
inside its card. Pixel proof in `.playground/local/pixel-narrow-play*.png`
shows the whole Speak/Simulate flow and the Result line inside the screen.
At 1200px the panes are still 537px each. The Flatpak was rebuilt, installed
and launched with `SPITCH_DEMO=play`, with no traceback.

Next: nothing required. The remaining Luma `ChoiceList` CHECKED warnings are
still upstream, unchanged by this work.

Final 2026-11-29 tweak: removed the `meta=("5 sentences",)` line from the play
header in `src/play.py`, so nothing sits below "Play". The header is 44px rather
than 66px at a phone width, leaving 636px for the panes, and every play state
still fits with no scroll. Pixel proof: `.playground/local/pixel-narrow-play-no-meta.png`.
Checks were green (187 tests) and the Flatpak was rebuilt, installed and launched
with `SPITCH_DEMO=play` with no traceback.

## Next session — feedback retries and score wash (t-6h8v3, 29 Nov 2026)

Ki asked for the after-transcribed state to stop stretching across the pane: a
capped player, buttons sized to their words, a centred hero result, a Retry
action, and a tint behind the feedback panel. Ki settled the ambiguous part in
chat: the first retry keeps its real score; only the final retry loses 10.

Done: `src/round.py` owns `retry_offer()` and `retry()` (below 66, two per
sentence max, one score per sentence in the round, 10 off the last one);
`src/play.py` shows Retry left of Next sentence with an honest notice below the
buttons and a 420px player clamp; `src/ui.py` shares the Welcome halftone in
`ScoreWash`, tinted green / amber / destructive by score and faded in over
320ms. Records still stores every attempt. The open question is whether
`storage.passing_levels()` should ignore superseded retry rows; it currently
averages all of them.

Check: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` and
`/usr/bin/python3 -m unittest discover -s tests -v` pass (195 tests, 1 skip).
Headless Xvfb probes at 390x790 and 1190x890 show a 250px column inside a
330x305 / 537x636 slot, correct Retry and notice text for all three low-score
states, and wash opacity rising from 0.05 to 1.00. The Flatpak was rebuilt,
reinstalled and launched with `SPITCH_DEMO=play-feedback`; no application
traceback. Retry on the final sentence was fixed so Speak has a current phrase
and shows feedback; see `.agents/skills/spitch-retry-loop`.

## Next session — feedback retries gotchas (t-6h8v3, late 29 Nov 2026)

Three headless-probe lessons were recorded as skills after this task:

- `spitch-stack-visible-child`: a `Gtk.Stack` probe reads the hidden child's
  `get_visible()` and reports True through blank pixels. Resolve the visible
  child first.
- `spitch-retry-loop`: the retry path touches the engine, the play page, speech,
  records and the summary; keep it pure in `RoundEngine` and unit-test the
  sequence.
- `spitch-document-portal-cleanup`: a nested document portal mounts private
  folders under the private `XDG_RUNTIME_DIR`, so clean up by unmounting, not
  by path.

Checks: `py_compile src/*.py` clean, 195 unit tests with 1 skip, flatpak built,
installed and launched with `SPITCH_DEMO=play-feedback`.

