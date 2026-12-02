---
name: build-appimage
description: Use when building, rebuilding, or troubleshooting the AppImage packaging — build-appimage.sh, bandcamp.spec, VLC plugin bundling, AppRun, or "why won't audio play in the AppImage". Covers the build flow, verification, and known gotchas.
---

# Build the AppImage

## What this is

The app ships as a single-file AppImage built with PyInstaller + `appimagetool`.
This skill covers the build flow and the packaging-specific gotchas that have
bitten this project before.

## Build

From the repository root, use the locked environment:

```bash
python -m pip install uv==0.9.15
uv sync --locked --extra dev --python 3.10
uv run --locked --extra dev packaging/build-appimage.sh
# -> build/Bandcamp-Player-x86_64.AppImage
```

The script:
1. runs `pyinstaller bandcamp.spec` (bundles the app + Qt + Python)
2. assembles `build/bandcamp-player.AppDir` (AppRun, .desktop, icon,
   `usr/lib/libvlc.so*`, required and optional VLC plugins, and the full
   non-system VLC library closure)
3. validates every direct VLC library dependency in the AppDir
4. collects Python and native license notices and maps every bundled native
   library to a source package
5. validates the notice bundle
6. packages it with `appimagetool`

## Verify

After a build, at minimum:

- `uv run --locked --extra dev env PYTHON=python packaging/smoke-audio.sh`
  decodes the MP3 fixture to valid WAV data.
- `BANDCAMP_API_SMOKE=1 ./build/Bandcamp-Player-x86_64.AppImage` succeeds.
- `./build/Bandcamp-Player-x86_64.AppImage` starts without errors.
- `build/bandcamp-player.AppDir/usr/share/doc/bandcamp-player/` contains
  `LICENSE`, `THIRD_PARTY_NOTICES.md`, `SOURCE_OFFER.md`,
  `NATIVE_LIBRARIES.md`, and license texts.
- A track actually plays audio (search → artist → album → play).

## Gotchas

- **VLC plugin set is intentionally trimmed.** Required plugins are fatal when
  absent. Optional plugins only warn. If audio stops working in the AppImage,
  the missing plugin is usually a demuxer or audio converter. MP3 needs
  `demux/libes_plugin.so`, `packetizer/libpacketizer_mpegaudio_plugin.so`, and
  `audio_filter/libaudio_format_plugin.so` (this VLC build has no
  `libmp3_plugin.so`). Keep `codec/libavcodec_plugin.so` and
  `demux/libavformat_plugin.so` as ffmpeg fallbacks.
- **The VLC dependency closure is bundled.** The build copies every non-glibc
  library from each plugin's `ldd` output into `usr/lib`. The validation step
  checks every `NEEDED` entry. A new plugin can therefore add new libraries.
  Do not ignore a missing-library build failure.
- **`bandcamp.spec` `_STRIP_BINARIES`** removes bundled `libvlc`/`libvlccore`/
  FFmpeg/fontconfig copies so they don't shadow the AppImage's own libraries in
  `LD_LIBRARY_PATH`. Don't remove it without testing playback in the built
  AppImage.
- **`AppRun`** sets `VLC_PLUGIN_PATH`, `PYTHON_VLC_LIB_PATH`, and fontconfig
  paths. It removes empty and relative `LD_LIBRARY_PATH` entries. An empty
  loader entry means the current directory. `--no-plugins-cache` and
  `--ignore-config` are passed to the VLC instance in
  `bandcamp_player/core/player.py` to keep startup fast and quiet.
- **Build artifacts are gitignored** (`build/`, `dist/`, `*.AppImage`).