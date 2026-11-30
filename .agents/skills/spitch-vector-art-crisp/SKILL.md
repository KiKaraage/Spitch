---
name: spitch-vector-art-crisp
description: Use when a big Spitch icon (the play-page mic or similar art) looks blurry, or when a themed/Lucide SVG is scaled far beyond its intrinsic size.
status: kept
---

# Draw big Spitch art from its own SVG at 3x

**Trigger:** A 72px+ icon looks soft and blurred, or a probe shows the art's texture is still 24x24 after being asked for a much larger size.

## Lesson

`Gdk.Texture.new_from_file()` rasterises an SVG at the file's intrinsic size. The kit's `lumaui-*-symbolic.svg` Lucide glyphs are 24x24 with thin strokes, so upscaling one to 72px is a 3x bitmap stretch. A themed `Gtk.Image` with a large `pixel_size` does the same thing.

Ship Spitch's own SVG in `data/` and load it through `ui.svg_art(name, size)`:

- resolve it with `ui.asset_path()` (Flatpak `/app/share/com.spitch.Spitch/data`, otherwise the source checkout's `data/`);
- rasterise with `GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size * 3, size * 3, True)`;
- draw it with `ui.VectorArt`, a plain widget that measures to `size` and snapshots the high-resolution texture into its allocation.

Do **not** swap in `Gtk.Picture`: it keeps the paintable's natural size, so a 288px raster makes the icon three times too big. The 20 freeform candidates and the chosen symmetric mic are in `.playground/local/mic-proposals/`; the shipped one is `data/spitch-mic.svg`, installed by both Flatpak manifests.

## Verify

Run `.playground/local/fix_probe.py narrow` under `xvfb-run -a dbus-run-session` with the PYTHONPATH from `.playground/run.toml`. The `play_idle` record should show a `VectorArt` widget of 96x96 with a 288x288 texture at every viewport. For pixels, run `.playground/local/capture_pixels.sh` and open `.playground/local/pixel-play.png`: the mic edges must be clean, with no disc or box around it. Then `py_compile` and the unit tests must pass, and the Flatpak must be rebuilt and launched after any art or manifest change.
