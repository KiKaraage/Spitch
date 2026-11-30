# Spitch handoff — plan: gate game start on a start-gate dialog (2026-11-30)

## Where things stand

The previous handoff items are done. Verified today: `/usr/bin/python3 -m py_compile src/*.py game/*.py tests/*.py` is clean and `/usr/bin/python3 -m unittest discover -s tests -v` reports 195 tests OK, 1 skipped. The Flatpak was rebuilt, installed and launched on 29 November. The last entries in the old handoff all said 'nothing required'. One old content question is still open and not a blocker: Ki asked for parakeet-ctc-0.6b; the catalogue ships sherpa's Parakeet TDT 0.6B v2 int8 instead. No task is waiting.

This file now holds the plan for Ki's 30 November ask. Nothing in this plan has been built: no app code, data, manifest or preferences were changed to prepare it. The working tree already held uncommitted edits in `.agents/skills/`, `docs/flatpak.md` and `tests/test_contract.py`; those were left untouched. Stage by explicit path when the work lands; never `git add .`.

## The ask

Before a round starts, open a dialog. Inside it, pick a practice kind on tabs, then pick the prompt language, the spoken language and the challenger with side switchers shaped like `[<] [ Selected Option ] [>]`, with a real slide animation. Each practice kind changes which languages and challengers are allowed:

- Echo (Ki's 'basic mode'): choose a language; offer only challengers that support it.
- Mismatch (Ki's 'cross-language challenge mode'): speak Language A while the challenger does not support A; for non-English prompts the scorer uses a spelling (romanisation) attached to each phrase, so English-only transcription can still be scored fairly. A cannot be English unless a brought challenger declares that it does not support English.
- Translate: show text in A, speak its translation in B, score against the translation. A and B are player-chosen; B is limited to languages covered by models already downloaded.

## Naming: need Ki's call

'Mode' is overloaded here: LumaUI has a `ModeSwitch` part, the app has a `demo mode`, and two of the three options already contain 'challenge'. Suggested canonical word: **drill** — a practice task defined by what the player says and what the scorer compares it to. Then the three choices are Echo drill, Mismatch drill and Translate drill. Avoid 'basic' as a name: `simple` is already a level id in `data/sentences/*.toml`.

Alternatives if Ki prefers a plainer word: exercise, task type, round type. Once settled, add it to the everyday-to-precise table in `.playground/knowledge/glossary.md` and use one word in code, tests and UI copy.

Open: does Ki want the kit's actual `TabBar` part, or a tab-like segmented control? `TabBar` is a full-width bottom place switcher that requires an icon per tab; `ModeSwitch(labels_only=True, fill=True)` is the kit's segmented control and reads as tabs inside a card. Recommendation: ModeSwitch for the dialog, pending a read of the live docs and runtime 44.

## Decisions to settle before code (blocking)

1. When does the dialog appear: on every Start, once with a remembered choice, or does it absorb and replace first-run onboarding? How does it interact with `Preferences.onboarding_done`, Settings' Replay setup and the `start` command in `src/main.py`?
2. Echo language choice: 'choose a language' reads as one language, but Settings currently keeps 20 multiselect checkboxes. Keep multiselect, or make this chooser single-select and reconcile with `.playground/knowledge/game-content-and-settings-decisions.md`?
3. Model support: curated challengers have `language` / `languages` in `src/models.py`; brought-your-own has none. Add a declared support language to BYO preferences, and what happens when it is blank (likely: refuse Mismatch with a plain reason)?
4. Spelling strings: who writes them for every non-English phrase (19 files, five levels, at least five phrases each)? Hand-author into the TOML, generate once into data, or ship the drill for a smaller first set? What does the player see when scoring used a spelling rather than the prompt text?
5. Translate content: where do B translations come from — a per-phrase translation field, a parallel sentence bank, or only English as B at first? Does 'models already downloaded' mean the installed challenger only, or every challenger whose files are on the device and which supports B?
6. Side switcher details: wrap around or disable at the ends; does changing A/B re-filter the challenger and does changing the challenger clear an incompatible A/B; keyboard arrows, 44px touch targets and reduced-motion behaviour.
7. Records: store drill, A and B per attempt (new SQLite columns with the same migration pattern as `round_id`), or keep old rows and label them honestly as from before drills existed?
8. Demo: add the gate and all three drills to `src/demo.py` SCREENS so headless probes can reach them without a mic or downloads.

## Work plan (one concern per commit)

1. Pure rules first: new `game/drills.py` (GTK-free) with drill ids, a chosen-state dataclass (prompt language, speech language, challenger), `allowed_languages`, `allowed_challengers` and `validate` returning plain reason strings. Extend `src/models.py` with an explicit supported-language set for curated and BYO challengers. Tests in `tests/test_drills.py` cover each drill, English A exclusion and BYO edge cases. No UI yet.
2. Sentence data: extend `game/sentences.py` `Phrase` with optional spelling and translation fields and keep `load_language` validation strict; add `spelling` to each non-English TOML phrase (decision 4) and translation data (decision 5). Contract tests make the required metadata explicit, so a missing string fails at load rather than producing a silent zero.
3. Scoring target: make the compared text an explicit input to `game/scoring.py` / `game/round.py` instead of always the shown sentence — Echo compares the original, Mismatch compares the spelling when transcription came back in English, Translate compares the B translation. Keep `scoring.normalize()` Unicode-aware (see the non-latin-scoring-was-zero note). Keep misheard-word marking aligned to the target the player was scored on, and say so in the feedback copy. Tests cover all three paths plus the simulated demo path.
4. Start-gate UI: new `src/start_gate.py`, a Luma `Card` shown with `LayerHost.window_host(opener).present_modal(...)`, following `src/challenger.py` for stack and discard behaviour. Mode tabs use the chosen part from the naming decision. The side switcher composes two Lucide chevron `IconOnlyButton`s and a `TypeLabel` over a `Gtk.Stack` with `SLIDE_LEFT` / `SLIDE_RIGHT`, respecting reduced motion and disabling at bounds. No hand-styled Luma parts: `@luma_*` tokens, `TypeLabel` roles, Lucide names.
5. Wire it: `src/main.py` opens the gate from `_start` and only starts a round on explicit confirmation; persist the chosen drill, A, B and challenger through `src/preferences.py`; `src/play.py`, `src/records.py` and Home show the drill and languages honestly; `src/inference.py` passes the recognizer language the rules allow; `src/demo.py` gains gate routes.
6. Prove and ship: both check commands above; headless GTK probes at 360 and 1024 px (resolve the visible `Gtk.Stack` child first — see the `spitch-stack-visible-child` skill), check slide direction and bounds; rebuild, reinstall and launch the Flatpak per `docs/flatpak.md`; add knowledge notes and skills for repeatable gotchas; update the glossary once the name is settled; commit atomically by explicit path.

## Guardrails

Follow `AGENTS.md` and `.playground/guide.md`: claim a task before editing, read the matching skill before fixing a repeatable symptom, keep scratch files in `.playground/local/`, never fake a score or an evidence file, and ask before deciding anything about app behaviour, cost or data. Luma guides change often: fetch https://simplyluma.com/llms.txt and the kit guide again before writing Luma UI, and check the installed runtime 44 API (`luma-runtime-api-check`) rather than trusting the source checkout.
