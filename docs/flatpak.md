# Flatpak build

Spitch ships as a Flatpak on the Luma Platform runtime 44. The two manifests in
`flatpak/` describe the same build: `com.spitch.Spitch.json` is the one the
commands below use, and `com.spitch.Spitch.yaml` is kept identical in structure
and values.

## Build and install locally

The build needs `flatpak-builder` and the Luma SDK 44. On a machine where you
are allowed to install packages, add the Luma remote and install the runtime
and SDK first:

```sh
flatpak remote-add --if-not-exists luma https://dl.simplyluma.com/luma.flatpakrepo
flatpak install luma org.projectluma.Platform//44 org.projectluma.Sdk//44
flatpak-builder --user --install --install-deps-from=luma build-dir \
  flatpak/com.spitch.Spitch.json
flatpak run com.spitch.Spitch
```

Swap the manifest path for the YAML file if you prefer that form. `build-dir`
and `.flatpak-builder/` are local build artifacts and stay out of commits.

Build status of this document: I did not run a real Flatpak build.
`flatpak-builder` is not installed on the machine where I wrote this, and the
project rules forbid installing packages on this computer. The commands above
come from the live Luma guides at `https://simplyluma.com/llms.txt`, specifically
build-an-app and publish-to-depot. What I did check locally: both commands in
`.playground/run.toml` pass, and the manifest parity, permission and install-list
contract tests pass. No claim is made that a Flatpak was built or installed.

## What the launcher does

`run` is both the Flatpak command (the desktop entry's `Exec=run`) and the local
development launcher.

- Source checkout: when `src/main.py` sits beside the script, `run` refreshes the
  build stamp with `python3 tools/write_build_info.py "$app_dir"`, then starts
  `src/main.py` with the source-tree LumaUI kit, the local typelibs and both
  `src/` and `game/` on `PYTHONPATH`. No Flatpak and no install step are involved.
- Installed Flatpak: there is no `src/main.py` beside `/app/bin/run`, so the same
  script runs `/app/share/com.spitch.Spitch/src/main.py` with `src/`, `game/` and
  `/app/lib/spitch-deps` on `PYTHONPATH`. `luma_appkit` comes from the Platform
  runtime, not from the app.

## Build stamp

`tools/write_build_info.py` writes `tools/_build_info_generated.py` with
`BUILD_COMMIT` and `BUILD_TIMESTAMP`. It reads the short git commit with
`git rev-parse --short=7 HEAD` and the UTC clock, or `SOURCE_DATE_EPOCH` when
that is set for reproducible builds. Missing git data becomes `unknown`, never a
guessed value. The manifest runs the generator before any install command, and
`run` runs it for source checkouts, so both paths agree.

Spitch has no About-dialog reader yet, so the stamp is currently informational.
A future About dialog needs a reader at `src/_build_info.py` (or an equivalent
module owned by the app code), and the generator target should move there once
that agent is ready. See the task handoff for that follow-up.

## What ships

The `application` module installs:

- `run` to `/app/bin/run`
- `src/*.py` to `/app/share/com.spitch.Spitch/src/`
- `game/*.py` to `/app/share/com.spitch.Spitch/game/`
- `data/sentences/*.toml` to `/app/share/com.spitch.Spitch/data/sentences/`
- the desktop entry, AppStream metainfo and SVG icon under `/app/share`

The `sherpa-onnx` module installs the pinned `sherpa-onnx==2.0.3` wheel to
`/app/lib/spitch-deps` at build time. Speech models are downloaded by the app's
own flow into an XDG cache directory at runtime, not by the Flatpak build.

## Permissions

`finish-args` asks for IPC, Wayland with an X11 fallback, DRI, pulseaudio and
network. Spitch has no host helper and no D-Bus service, so there is no
`--talk-name` grant. There are no `--filesystem` grants; app data stays in XDG
folders.
