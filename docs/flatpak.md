# Flatpak build

Spitch ships as a Flatpak on the Luma Platform runtime 44. The two manifests in `flatpak/` describe the same build: `io.github.kikaraage.Spitch.json` is the one the commands below use, and `io.github.kikaraage.Spitch.yaml` is kept identical in structure and values.

## Build and install locally

Here `flatpak-builder` is installed as the Flatpak app `org.flatpak.Builder` (1.4.12); there is no host binary. The Luma 44 runtime and SDK are installed too. Build from the project root:

```sh
flatpak run --filesystem=home org.flatpak.Builder --user --force-clean --install \
  .playground/local/flatpak-build flatpak/io.github.kikaraage.Spitch.json
flatpak run io.github.kikaraage.Spitch
```

Drop `--install` to build without installing. Swap the manifest path for the YAML file if you prefer that form. The build dir and `.flatpak-builder/` are local artifacts and stay out of commits; the chosen build dir sits under `.playground/local/`.

The Builder app downloads sources with its own network access, but build commands run in a network-isolated sandbox. So the sherpa-onnx module takes its two wheels from pinned `type: file` sources with sha256 hashes, and pip installs them with `--no-index --find-links=.`. A build needs no network at build-command time. The cp314 wheel matches the SDK's Python 3.14.

Build status: a real build and user install succeeded on 25 November 2026 with Builder 1.4.12 and Luma SDK 44, and was rebuilt on 26 November at commit `dbda8e4` with the About card and demo routes, and twice more on 29 November: with the page-sequence fixes, including `data/spitch-mic.svg`, and with the feedback retry and score-wash change. `flatpak list` shows `io.github.kikaraage.Spitch` version 0.1.0 on branch `master`. The installed app was launched under `xvfb-run -a dbus-run-session -- flatpak run io.github.kikaraage.Spitch` and stayed up with no traceback; `SPITCH_DEMO=about flatpak run io.github.kikaraage.Spitch` also stayed up. Builder sets `SOURCE_DATE_EPOCH`, so the installed stamp shows the source commit time, not the wall-clock build time. That proves the package builds, installs and starts. It does not prove live speech recognition, model downloads, phone presentation or the Luma native conformance lanes; the evidence file stays unclaimed.

`io.github.kikaraage.Spitch` version 0.1.0 on branch `master`. The installed app was launched under `xvfb-run -a dbus-run-session -- flatpak run io.github.kikaraage.Spitch` and stayed up with no traceback; `SPITCH_DEMO=about flatpak run io.github.kikaraage.Spitch` also stayed up. Builder sets `SOURCE_DATE_EPOCH`, so the installed stamp shows the source commit time, not the wall-clock build time. That proves the package builds, installs and starts. It does not prove live speech recognition, model downloads, phone presentation or the Luma native conformance lanes; the evidence file stays unclaimed.

## Private-bus launch rule

Do not repeat that launch command without isolation. A second document portal started by `dbus-run-session` with the shared `XDG_RUNTIME_DIR` lazy-unmounts the host `doc` mount when the private bus exits, and every Flatpak then fails with `bwrap: Can't find source path /run/user/1000/doc/by-app/<app-id>` ([flatpak/xdg-desktop-portal#2140](https://github.com/flatpak/xdg-desktop-portal/issues/2140)).

Give the private session its own `XDG_RUNTIME_DIR` with `mktemp -d`, and do not remove it afterwards: the nested `org.freedesktop.portal.Desktop` re-exports the document mount, so a hard `rm -rf` of the runtime dir fails with `Operation not permitted`. If the mount is already gone, `systemctl --user restart xdg-document-portal.service` restores it; see the `document-portal-recovery` skill.

## What the launcher does

`run` is both the Flatpak command (the desktop entry's `Exec=run`) and the local development launcher.

- Source checkout: when `src/main.py` sits beside the script, `run` refreshes the build stamp with `python3 tools/write_build_info.py "$app_dir"`, then starts `src/main.py` with the source-tree LumaUI kit, the local typelibs and both `src/` and `game/` on `PYTHONPATH`. No Flatpak and no install step are involved.
- Installed Flatpak: there is no `src/main.py` beside `/app/bin/run`, so the same script runs `/app/share/io.github.kikaraage.Spitch/src/main.py` with `src/`, `game/` and `/app/lib/spitch-deps` on `PYTHONPATH`. `luma_appkit` comes from the Platform runtime, not from the app.

## Build stamp

`tools/write_build_info.py` writes `tools/_build_info_generated.py` with `BUILD_COMMIT` and `BUILD_TIMESTAMP`. It reads the short git commit with `git rev-parse --short=7 HEAD` and the UTC clock, or `SOURCE_DATE_EPOCH` when that is set for reproducible builds. Missing git data becomes `unknown`, never a guessed value. The manifest runs the generator before any install command, then installs the result at `/app/share/io.github.kikaraage.Spitch/_build_info_generated.py`; `run` regenerates `tools/_build_info_generated.py` for source checkouts. The generated module is gitignored in both cases.

`src/build_info.py` reads that stamp: the AppStream version is mirrored as a constant (the TOML is not installed), and `src/about.py` follows Juno's modal card layout. It shows a clickable `0.1.0 (<short commit>)` button, the description and the build date converted to the user's local zone. The reader looks under `/app/share` first, then in the source checkout, and falls back to `unknown` rather than guessing. `SPITCH_BUILD_STAMP` overrides the path, which keeps the reader unit-testable.

## What ships

The `application` module installs:

- `run` to `/app/bin/run`
- the generated `_build_info_generated.py` to `/app/share/io.github.kikaraage.Spitch/`
- `src/*.py` to `/app/share/io.github.kikaraage.Spitch/src/`
- `game/*.py` to `/app/share/io.github.kikaraage.Spitch/game/`
- `data/sentences/*.toml` to `/app/share/io.github.kikaraage.Spitch/data/sentences/`
- the desktop entry, AppStream metainfo and SVG icon under `/app/share`

The `sherpa-onnx` module installs pinned `sherpa-onnx==2.0.3` and `sherpa-onnx-core==2.0.3` wheels, downloaded as hashed manifest sources, to `/app/lib/spitch-deps` at build time. Speech models are downloaded by the app's own flow into an XDG cache directory at runtime, not by the Flatpak build.

## Permissions

`finish-args` asks for IPC, Wayland with an X11 fallback, DRI, pulseaudio and network. Spitch has no host helper and no D-Bus service, so there is no `--talk-name` grant. There are no `--filesystem` grants; app data stays in XDG folders.
