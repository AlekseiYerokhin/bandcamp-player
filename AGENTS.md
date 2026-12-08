# AGENTS.md

Project guide for AI coding agents working in this repository.

## Mandatory rule: write in ASD-STE100

All agents must write all text in ASD-STE100 Simplified Technical English.
This rule has the highest priority. It applies to every change in this
repository.

This text includes:

- Code comments and docstrings
- Commit messages
- Pull request titles and descriptions
- Documentation (README.md, AGENTS.md, CHANGELOG.md, PLAN.md)
- User interface text and log messages
- Messages to the user

Rules:

- Use the approved words of ASD-STE100. Use one word for one meaning.
- Use the technical names of the project (for example `PlaybackQueue`,
  `curl_cffi`).
- Write short sentences. Maximum: 20 words for an instruction, 25 words for
  a description.
- Write one instruction in one sentence.
- Use the active voice.
- Use the simple present tense.
- Do not use slang, idioms, or metaphors.
- Do not use more than three nouns together.

## What this is

A desktop **Bandcamp player**: PySide6 (Qt6) UI + libVLC playback + Bandcamp's
undocumented mobile JSON API. Shipped as a single-file AppImage.

The data layer talks to `bandcamp.com/api/mobile/*` directly over HTTPS.

## Commands

```bash
# Run from source (needs libvlc installed)
source venv/bin/activate
python main.py

# Tests (no network; HTTP is mocked)
pytest

# Lint
ruff check .

# Build the AppImage -> build/Bandcamp-Player-x86_64.AppImage
./packaging/build-appimage.sh
```

`venv/` is the local virtualenv; use `venv/bin/python` and `venv/bin/pip` if
not activated.

## Architecture

```
main.py -> Controller -> BandcampEngine -> BandcampAPI  (data, worker threads)
                      -> AudioPlayer     -> libVLC      (playback)
         MainWindow  <- Qt signals
```

- `bandcamp_player/core/bandcamp_api.py` — **pure, Qt-free** API client. All HTTP lives
  here. Functions: `search`, `band_details`, `tralbum_details`; normalizers
  return plain dicts. Raises `BandcampAPIError` on any failure.
- `bandcamp_player/core/engine.py` — `QObject`; runs each API call on a bounded
  `ThreadPoolExecutor` and emits `search_results_ready` / `album_data_ready` /
  `artist_data_ready` (`bool, payload`). Never block the GUI thread here.
- `bandcamp_player/core/controller.py` — wires UI events to engine/player; owns a
  `PlaybackQueue` (what plays) separate from the tracklist *view*, and a navigation
  stack (`_nav_stack`) for Back. Playback must survive browsing to other albums.
- `bandcamp_player/core/player.py` — thin libVLC wrapper.
- `bandcamp_player/ui/main_window.py` — window shell (search bar, player bar,
  stacked central area); the views live in `ui/views.py`, cards in `ui/cards.py`.

## Conventions

- UI text/labels are English. Keep the dark theme in `_apply_styles`.
- Data is identified by **IDs** (`band_id`, `tralbum_id`), not URLs.
- Album art URL: `https://f4.bcbits.com/img/a{art_id}_{size}.jpg`.
  Band image URL: `https://f4.bcbits.com/img/{image_id:010d}_{size}.jpg`.
- Keep `bandcamp_api.py` free of Qt imports so it stays unit-testable.

## Gotchas

- **Transport: `curl_cffi` with a pinned TLS fingerprint, not `urllib`.**
  Bandcamp's Fastly CDN gates the JSON API by TLS fingerprint (JA3/JA4).
  Plain `urllib`, `requests`, and system `curl` get a JS challenge page.
  `curl_cffi` reproduces a browser fingerprint. Use a specific version, not
  the `"chrome"` alias: the alias tracks the newest Chrome, and Fastly may
  challenge it. `BandcampAPI.IMPERSONATIONS` lists the fallbacks. The client
  caches the first fingerprint that returns JSON. Caught live on 2026-10-11
  and again on 2026-11-10 (`chrome150` was blocked).
- **Album search images.** The autocomplete `img` field is malformed for
  albums (`{id}_3.jpg` → 404). Build album/track images from `art_id` instead.
  Artist `img` is fine as-is.
- **VLC plugin set is intentionally trimmed** in `packaging/build-appimage.sh`.
  Missing required plugins fail the build. If audio stops working, the missing
  plugin is usually a demuxer or audio converter. MP3 needs
  `demux/libes_plugin.so`, `packetizer/libpacketizer_mpegaudio_plugin.so`, and
  `audio_filter/libaudio_format_plugin.so`. The build also bundles and
  validates the full non-system VLC library closure.
  `packaging/smoke-audio.sh` checks real MP3 decoding.
- **Trim Qt, not required VLC plugins.** `bandcamp.spec` excludes unused
  QtQuick/Qml/Pdf modules, GTK theme libraries, and Qt translations. Do not
  remove required FFmpeg plugins to reduce size. They are decoding fallbacks.
- **License notices are mandatory.** `packaging/collect-licenses.py` maps every
  bundled native library to a dpkg package and copies its copyright file.
  The build fails if a notice file is absent or a native library is unmapped.
  Keep the project license, third-party notices, and source offer in the
  AppImage and release assets.
- **AppRun removes empty and relative `LD_LIBRARY_PATH` entries.** An empty
  loader entry means the current directory. Keep only absolute, non-empty
  entries after the bundled library path.
- **`bandcamp.spec` `_STRIP_BINARIES`** removes bundled `libvlc`/FFmpeg/
  fontconfig copies so they don't shadow the AppImage's own libraries. Don't
  remove it without testing playback in the built AppImage.
- **`build/` is shared by setuptools and the AppImage script.** `pip wheel`
  stages into `build/lib`; if a stale `build/lib` survives a package rename,
  it leaks the old package into the wheel. Clean `build/lib` (or run the
  AppImage script, which wipes `build/`) before building a wheel.
- **Stream URLs play without a Referer** (mobile `streaming_url` is
  referer-tolerant). No referer logic is needed.
- **Search has no pagination** (autocomplete, ≤50 best-match results) — there is
  no "Load More".
- **`Signal(int, ...)` is a 32-bit C++ int.** Bandcamp IDs (e.g.
  `tralbum_id` 4199458029) overflow it. Use `Signal('qint64')` for any signal
  carrying an ID. Int-typed signals also **truncate floats** (0.35 → 0) — use
  `Signal(float)` for anything that carries a fractional value (e.g. MPRIS
  volume).
- **libVLC `pause()` toggles.** Calling it twice resumes playback. Use
  `set_pause(1)` / `set_pause(0)` when a command must mean "paused"
  unconditionally (e.g. MPRIS `Pause`).
- **`play()` on an Ended media is silently ignored** while `AudioPlayer.play()`
  still emits state 1 (UI shows "paused" but nothing plays). Reset
  `_current_track_index = -1` when the last track ends so Play restarts the
  album.
- **libVLC cannot seek before it parses the media.** `set_position()` does
  nothing while `get_length()` is not positive. It returns `-1` before parsing.
  Session restore passes the saved position to `load_and_play(start_ms=...)`.
  The player applies it on the first position tick after the length is known.
- **`QSettings` returns comma-separated strings as a list on Linux.** Do not
  call `str()` on a stored value and expect a string. Handle both `list` and
  `str` when you read a settings value. The session nav stack uses `|` as the
  separator to avoid this behavior.
- **MPRIS `Quit` must reach `QApplication.quit()`** (via `window._quit_app`),
  not just emit the window's `closing` signal — that only runs cleanup.
- **Never touch `QTimer` or widgets from non-GUI threads** (engine worker,
  libVLC event callbacks, the MPRIS asyncio thread). Marshal back to the GUI
  via Qt signals (queued connection); queued signals only deliver while the
  GUI thread runs `app.exec()`.
- **Guard async UI updates against deleted C++ objects.** After an async
  image load or worker result, check `shiboken6.isValid(obj)` before touching
  the widget, and abort in-flight loads when a view is cleared.
  `QPointer` is **not** importable from `PySide6.QtCore`.
- **dbus-next MPRIS service** (`bandcamp_player/mpris.py`) must call
  `loop.run_forever()` after registering the name, or nothing is ever served.
  Read-only properties need `access=PropertyAccess.READ`; the D-Bus signature
  strings need a module-level `# ruff: noqa: F821, F722`; `Position` is in
  microseconds.
- **CI AppImage builds must install all runtime Python deps** (missing
  `dbus-next` caused a `ModuleNotFoundError` at AppImage launch). Keep GitHub
  Actions runtimes current (Node 24+).

## Testing

- `tests/` uses `pytest`. `bandcamp_api.py` is tested with a faked curl_cffi
  session — **no live network calls in tests**.
- When changing API parsing, update the fixtures in the tests accordingly.

## Git workflow

- **Every task gets its own branch.** Start each task on a fresh branch (e.g.
  `feat/my-feature`); `main` stays releasable and is never worked on directly.
- **One task = one branch.** A task stays on a single branch — do not
  preemptively split it into several branches. Branches of **up to ~3 commits
  are fine without asking**. If a task would need **more than 3 commits**,
  always **ask the user first** whether to keep going on the same branch or
  split into separate tasks (each on its own branch). Don't bundle unrelated
  changes into one commit.
- **Agree the scope first.** Before starting, confirm with the user what the
  task is and roughly how it breaks down, so the branch stays focused.
- **Ask before every commit.** Never commit without the user's explicit
  approval — even when the change is small or the task was previously agreed.
- Don't commit build artifacts (`build/`, `dist/`, `*.AppImage`).
