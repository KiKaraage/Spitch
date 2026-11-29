# Spitch

A small game for a clearer voice. **Right now this folder holds the GTK 4 + LumaUI scaffolding only.** The game is parked in `game/` until we pick it up.

## What runs today

`src/main.py` is the running app. It has:

- the switcher: three views (Home, Records, Settings) as a `ModeSwitch` in the corner pill,
- the play page behind Home's start button: the two panes and a back button,
- an `Adw.Breakpoint` that puts the play-page panes side by side on wide windows,
- one `CommandRegistry` driving the app menu and the Start command.

Run it from this folder:

```sh
python3 src/main.py
```

In Playground Preview it opens on `/usr/bin/python3`. See `.playground/run.toml` for the two environment workarounds this computer needs.

## What is parked for later

`game/` holds the first pass at the actual game: phrases by length, word-level clarity scoring, a SQLite score store, an ONNX Whisper recognizer and mic capture. It is not wired into the running app yet. `tests/test_core.py` still checks that code.

## Project layout

- `src/main.py`: the running LumaUI app, the switcher and the play page
- `game/`: the parked game first pass
- `tests/`: scaffold checks and parked game checks
- `luma-app.toml`, `data/`, `flatpak/`, `verification/`: Luma app contract and packaging
- `.playground/run.toml`: how Preview runs and checks the app
