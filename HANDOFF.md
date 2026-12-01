# Spitch handoff — challenge-mode start gate: settled design and build plan (2026-11-30)

## Where things stand

The previous handoff items are done. Verified today: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` is clean and `/usr/bin/python3 -m unittest discover -s tests -v` reports 195 tests OK, 1 skipped. The Flatpak was rebuilt, installed and launched on 29 November. The last entries in the old handoff all said 'nothing required'. One old content question is still open and not a blocker: Ki asked for parakeet-ctc-0.6b; the catalogue ships sherpa's Parakeet TDT 0.6B v2 int8 instead. No task is waiting.

This file now holds the plan for Ki's 30 November ask. Nothing in this plan has been built: no app code, data, manifest or preferences were changed to prepare it. The working tree already held uncommitted edits in `.agents/skills/`, `docs/flatpak.md` and `tests/test_contract.py`; those were left untouched. Stage by explicit path when the work lands; never `git add .`.

## The ask

Before a round starts, open a dialog. Inside it, pick a practice kind on tabs, then pick the prompt language, the spoken language and the challenger with side switchers shaped like `[<] [ Selected Option ] [>]`, with a real slide animation. Each practice kind changes which languages and challengers are allowed:

- Echo (Ki's 'basic mode'): choose a language; offer only challengers that support it.
- Mismatch (Ki's 'cross-language challenge mode'): speak Language A while the challenger does not support A; for non-English prompts the scorer uses a spelling (romanisation) attached to each phrase, so English-only transcription can still be scored fairly. A cannot be English unless a brought challenger declares that it does not support English.
- Translate: show text in A, speak its translation in B, score against the translation. A and B are player-chosen; B is limited to languages covered by models already downloaded.

## Naming: settled

Ki accepted 'mode' or 'type' and chose **Choose your challenge** as the dialog title. The three choices are **Echo**, **Mismatch** and **Translate**, each with a description shown below the selector. Code uses mode ids `echo`, `mismatch`, `translate`; copy says 'challenge mode'. Do not call one option 'basic': `simple` is already a level id in `data/sentences/*.toml`.

The mode tabs use `ModeSwitch(labels_only=True, fill=True)`: the kit's segmented control reads as tabs inside a card. `TabBar` is a full-width bottom place switcher needing an icon per tab, so it is not right here. Verify against the live docs and runtime 44 before coding.

## Decisions Ki settled on 30 November

1. Gate timing: **Choose your challenge** opens on **every Start**; the previous choice is remembered and preselected. Cancel starts no round and saves nothing.
2. Onboarding: add an explanation of the three modes before the 'Ready to play' state, so a first-run player knows what Start will ask.
3. Spelling strings are **generated**, not hand-authored: generate them offline into the sentence data so the runtime needs no new dependency.
4. Mode tabs: `ModeSwitch(labels_only=True, fill=True)` (the latter option).
5. Side switchers **wrap around** at both ends; changing the language re-filters the challenger and vice versa.
6. Echo offers only models supporting the chosen language; Mismatch needs a model that does not support Language A (English A requires a brought challenger declaring a non-English-only model); Translate shows A and scores the spoken B translation against stored translation text.

Still open, not blocking the first pass: **where B translations come from**. The build assumes generated English translations as the first B (pivot); other B languages stay unavailable until translation data exists, and the UI says so plainly. Curated challengers already carry `language` / `languages` in `src/models.py`; BYO needs a declared language, and blank means Mismatch refuses with a plain reason.

## Work plan (one concern per commit)

1. Pure rules first: new `game/drills.py` (GTK-free) with drill ids, a chosen-state dataclass (prompt language, speech language, challenger), `allowed_languages`, `allowed_challengers` and `validate` returning plain reason strings. Extend `src/models.py` with an explicit supported-language set for curated and BYO challengers. Tests in `tests/test_drills.py` cover each drill, English A exclusion and BYO edge cases. No UI yet.
2. Sentence data: extend `game/sentences.py` `Phrase` with optional spelling and translation fields and keep `load_language` validation strict; add `spelling` to each non-English TOML phrase (decision 4) and translation data (decision 5). Contract tests make the required metadata explicit, so a missing string fails at load rather than producing a silent zero.
3. Scoring target: make the compared text an explicit input to `game/scoring.py` / `game/round.py` instead of always the shown sentence — Echo compares the original, Mismatch compares the generated spelling when transcription came back in English, Translate compares the stored English translation (the first B pivot). Keep `scoring.normalize()` Unicode-aware (see the non-latin-scoring-was-zero note). Keep misheard-word marking aligned to the target the player was scored on, and say so in the feedback copy. Tests cover all three paths plus the simulated demo path.
4. Start-gate UI: new `src/start_gate.py`, a Luma `Card` shown with `LayerHost.window_host(opener).present_modal(...)`, following `src/challenger.py` for stack and discard behaviour. Mode tabs use the chosen part from the naming decision. The side switcher composes two Lucide chevron `IconOnlyButton`s and a `TypeLabel` over a `Gtk.Stack` with `SLIDE_LEFT` / `SLIDE_RIGHT`, respecting reduced motion and disabling at bounds. No hand-styled Luma parts: `@luma_*` tokens, `TypeLabel` roles, Lucide names.
5. Wire it: `src/main.py` opens the gate on **every** `_start` and only starts a round on explicit confirmation; persist the chosen mode, A, B and challenger through `src/preferences.py` as the preselection for next time; `src/onboarding.py` explains the modes before Ready; `src/play.py`, `src/records.py` and Home show the mode and languages honestly; `src/inference.py` passes the recognizer language the rules allow; `src/demo.py` gains gate routes.
6. Prove and ship: both check commands above; headless GTK probes at 360 and 1024 px (resolve the visible `Gtk.Stack` child first — see the `spitch-stack-visible-child` skill), check slide direction and bounds; rebuild, reinstall and launch the Flatpak per `docs/flatpak.md`; add knowledge notes and skills for repeatable gotchas; update the glossary once the name is settled; commit atomically by explicit path.

## Guardrails

Follow `AGENTS.md` and `.playground/guide.md`: claim a task before editing, read the matching skill before fixing a repeatable symptom, keep scratch files in `.playground/local/`, never fake a score or an evidence file, and ask before deciding anything about app behaviour, cost or data. Luma guides change often: fetch https://simplyluma.com/llms.txt and the kit guide again before writing Luma UI, and check the installed runtime 44 API (`luma-runtime-api-check`) rather than trusting the source checkout.

## Next session — 2026-11-30 (challenge-mode start gate, t-2e5h8)

Ki settled the design and the feature is built. Every Start opens the **Choose your challenge** card in `src/start_gate.py` with the previous choice preselected; Cancel, Escape and the scrim save nothing. The three modes are Echo, Mismatch and Translate. The tab-like selector is `ModeSwitch(labels_only=True, fill=True)`; Language A/B and challenger use Lucide chevron side switchers that wrap at both ends and slide a `Gtk.Stack` left or right, off under `reduced_motion()`. Changing a language re-filters the challenger and vice versa through `game/modes.py::clamp_choice`. Onboarding now explains the three modes before Ready.

Sentence metadata is generated once and shipped: every non-English TOML phrase has a romanised `spelling` and an English `translations.en`, with the generator and payload in `tools/`. `src/play.py` scores against `challenge_target(phrase, choice)`: Echo the shown text, Mismatch the spelling, Translate the stored English translation. Language B is currently English only; other B languages need translation data before they can be offered. Records still store the shown prompt and do not tag attempts with the mode.

Checks: py_compile clean; 251 unit tests OK (1 skip). A headless Xvfb/dbus probe opened the modal and checked the title, description, slide direction, wrap, B visibility, Cancel saving nothing, Start saving and opening Play, and the onboarding explanation. The Flatpak was rebuilt, installed and launched with `SPITCH_DEMO=start-gate`; it stayed up with no application traceback. The known upstream `ChoiceList` CHECKED warnings and a missing custom-accent.css warning remain.

Next: translations for B languages other than English; tag stored attempts with the mode; live speech with a real microphone is still unverified on this host. Pre-existing uncommitted edits in `.agents/skills/`, `docs/flatpak.md` and `tests/test_contract.py` were left untouched.

## Next session — 2026-11-30 (start-gate follow-up)

Ki's three notes are done. Settings no longer has a Languages section: language choice lives only in the start gate. The previous/next buttons works now: LumaUI's `IconOnlyButton` calls `on_click()` with **no argument**, and the old `lambda _b: ...` raised `TypeError` on every click. The dialog is narrower (400px request, 352px measured); each value box is a fixed 288px with the inner label's natural request capped, so the chevron buttons sit near the card edges and never shift when the value changes.

Checks: py_compile clean; 251 tests OK (1 skip). A headless click probe drove the real `clicked` signal on both chevrons (red before the fix, green after). A geometry probe at 760px measured card 352px, value 288px, previous x=199 and next x=523 inside the card. Flatpak rebuilt, installed and launched. Pitfall recorded in `.agents/skills/lumaui-dialog-fixed-value-width`.

## Next session — 2026-11-30 (gate states and wells)

Ki's four notes are done in `src/start_gate.py`. Each side switcher now sits in a Luma `Inset(padding="none")` well; the chevrons use the raised icon-button surface (the kit has no "secondary" variant, so raised is the secondary treatment). A selector with one or zero choices disables both arrows. The main button reads **Download** whenever the selected challenger's files are missing and **Start** when installed; pressing Download opens the shared challenger download flow, which returns to the gate after install or discard. A probe confirmed the "Download" label, the inset CSS class, raised chevrons and disabled arrows in the empty-challenger Mismatch state.

Checks: py_compile clean; 251 tests OK (1 skip). Headless state probe green. Pitfall: LumaUI `Button` has `label_widget.get_label()`; `get_label()` returns None. The probe was deleted. Flatpak rebuild pending on this turn.

## Next session — 2026-12-01 (sentence bank rebuilt)

The 1,805 `— variant N.` placeholders are gone. Every language now has 25 real phrases per level (2,500 total), each non-English phrase with a romanised `spelling` and an English `translations.en`. `tools/sentences_source/*.json` is the source of truth; `tools/generate_sentences.py` validates and writes `data/sentences/*.toml`, and `tests/test_sentence_metadata.py` rejects placeholders and missing romanisation. The old stale payload was removed; `tools/generate_sentence_metadata.py` is a compatibility wrapper.

Checks: all 20 TOMLs parse on Python 3.14; `generate_sentences.py --check` clean; py_compile clean; 257 tests OK (1 skip); Flatpak rebuilt, installed and launched with no traceback. Inside the installed Flatpak, de/ar/zh/en each load 5 levels × 25 phrases with no `variant`.

Next: native-speaker review of the new sentences and romanisations (especially ar/he/hi/ja/ko/zh and the long level-5 sentences); translations for B languages other than English; tag stored attempts with the mode. Commit `cfa962d`.
