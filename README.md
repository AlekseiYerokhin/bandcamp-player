# Bandcamp Player

[![Release](https://img.shields.io/github/v/release/AlekseiYerokhin/bandcamp-player?label=release&color=0cacd7)](https://github.com/AlekseiYerokhin/bandcamp-player/releases/latest)

A desktop music player for [Bandcamp](https://bandcamp.com), built with **PySide6 (Qt6)** and **libVLC**, shipped as a single-file **AppImage**.

Search Bandcamp, browse an artist's discography, open an album's tracklist, and stream it — with a clean, dark, native-feeling UI.

## Download

Grab the latest AppImage from the [releases page](https://github.com/AlekseiYerokhin/bandcamp-player/releases/latest) — no installation, no system Python or VLC required:

```bash
wget https://github.com/AlekseiYerokhin/bandcamp-player/releases/latest/download/Bandcamp-Player-x86_64.AppImage
chmod +x Bandcamp-Player-x86_64.AppImage
./Bandcamp-Player-x86_64.AppImage
```

Verify the download against the published checksum:

```bash
wget https://github.com/AlekseiYerokhin/bandcamp-player/releases/latest/download/Bandcamp-Player-x86_64.AppImage.sha256
sha256sum -c Bandcamp-Player-x86_64.AppImage.sha256
```

> [!NOTE]
> Bandcamp has no public content API, so this app talks to the same undocumented JSON endpoints the official mobile apps use. No scraping, no embedded browser.

<p align="center">
  <img src="docs/screenshot-album.png" alt="Bandcamp Player — album view" width="640">
</p>

---

## Features

- **Search** artists, albums, and tracks across Bandcamp
- **Artist pages** with bio, photo, and full discography
- **Album / track pages** with tracklist, durations, and cover art
- **Streaming playback** with play/pause, next/previous, millisecond-accurate seek, volume, and elapsed/total time
- **Keyboard shortcuts** — `Space` play/pause, `Ctrl+Up`/`Ctrl+Down` volume, `Ctrl+Right`/`Ctrl+Left` seek ±5s
- **Auto-advance** through an album, driven by libVLC end-of-track events (a failed track stops cleanly instead of skipping ahead)
- **Visible errors** — loading views appear immediately, and failures stay visible with a Retry action
- **MPRIS integration** — system media keys and desktop playback controls (Linux)
- **License notices** — Help menu access to project, Python, Qt, VLC, FFmpeg, and native library notices
- **Back navigation** that remembers whether you came from search or an artist page
- **Single-file AppImage** — no installation, no system Python required

## Limitations

- **No purchase / download** — this is a streaming player; it cannot buy or download releases.
- **Not all tracks stream** — Bandcamp only exposes streaming URLs for tracks the artist has enabled for preview. Those are shown greyed out.
- **Search is autocomplete** — the underlying mobile search returns at most ~50 best-match results with no pagination, so there is no "Load More".
- **No offline mode** — playback requires a network connection and a working link to Bandcamp's media CDN.
- **MPRIS is playback-only** — no tracklist management or playback-rate control (playback rate is fixed at 1.0).

## Tech stack

| Layer | Choice |
|---|---|
| UI | PySide6 / Qt6 Widgets |
| Playback | python-vlc (libVLC) |
| Data | Bandcamp mobile JSON API via `curl_cffi` (Chrome TLS impersonation) |
| Packaging | PyInstaller → AppImage |

## Architecture

```
┌──────────────┐   Qt signals   ┌──────────────┐   worker threads   ┌───────────────┐
│  UI (Qt)     │ ─────────────▶ │  Controller  │ ─────────────────▶ │ BandcampEngine│
│ main_window  │ ◀───────────── │              │ ◀───────────────── │  + BandcampAPI│
└──────────────┘                └──────┬───────┘                    └───────┬───────┘
                                       │ playback                            │ HTTPS (JSON)
                                       ▼                                     ▼
                                ┌──────────────┐                    ┌────────────────┐
                                │  AudioPlayer │                    │ bandcamp.com/  │
                                │  (libVLC)    │                    │ api/mobile/... │
                                └──────────────┘                    └────────────────┘
```

- `bandcamp_player/core/bandcamp_api.py` — pure, Qt-free API client (search, artist, album), with retry + throttling
- `bandcamp_player/core/engine.py` — `QObject` that runs API calls on a thread pool and emits Qt signals
- `bandcamp_player/core/controller.py` — wires UI events to the engine and player; owns navigation state
- `bandcamp_player/core/player.py` — libVLC wrapper
- `bandcamp_player/ui/main_window.py` — window shell: search bar, player bar, stacked central area
- `bandcamp_player/ui/views.py` — search results, artist discography, and tracklist views

## Engineering highlights

- **Dropped QtWebEngine for the mobile API.** The first version rendered Bandcamp pages in a headless Chromium and scraped the DOM. It worked, but the AppImage weighed **183 MB** and started slowly. Rewriting the data layer against Bandcamp's mobile JSON API cut the initial bundle to **65 MB** and made fetches several times faster. The current portable VLC closure brings the AppImage to about **125 MB**.
- **Chrome TLS impersonation instead of `urllib`.** Bandcamp's Fastly CDN gates the JSON API by TLS fingerprint (JA3/JA4): plain `urllib`, `requests`, and system `curl` all get a JS challenge page, while a Chrome TLS ClientHello is served normally. `curl_cffi` reproduces Chrome's TLS fingerprint, so the app reads the API directly with no browser engine embedded.
- **VLC inside an AppImage.** Bundling `libvlc`, `libvlccore`, their complete dependency closure, and a hand-picked set of plugins (demuxers, decoders, the `es` elementary-stream demux, the `mpegaudio` packetizer, the `gnutls` TLS plugin) so HTTPS streaming works out of the box — no system VLC required. The build fails when a required plugin or library is absent.
- **PyInstaller hygiene.** Excluded bundled `libvlc`/FFmpeg/fontconfig copies that shadowed the AppImage's own libraries, and passed `--no-plugins-cache` / `--ignore-config` to libVLC for deterministic, quiet startup.
- **Event-driven playback.** Track-end and stream errors come from libVLC events, not a polling timer — pausing near the end of a track no longer skips forward, and a broken stream stops cleanly instead of silently leaving the UI stuck on "playing".
- **MPRIS on the session bus.** The player registers an `org.mpris.MediaPlayer2` service via `dbus-next` in a background asyncio thread, so system media keys and desktop applets control playback and show now-playing metadata.
- **Safe AppRun library path.** The AppImage puts its `usr/lib` first. `AppRun` keeps only absolute, non-empty entries from an existing `LD_LIBRARY_PATH`, so the current directory cannot enter the loader path.

## Getting started

### Prerequisites

- Python 3.10+
- VLC libraries (`libvlc`)

```bash
# Debian / Ubuntu
sudo apt install libvlc-dev vlc-plugin-base

# Arch
sudo pacman -S vlc

# Fedora
sudo dnf install vlc
```

### Run from source

```bash
python -m venv venv
source venv/bin/activate
pip install -e '.[dev]'
python main.py
```

## Build the AppImage

The release build uses the locked development environment:

```bash
python -m pip install uv==0.9.15
uv sync --locked --extra dev --python 3.10
uv run --locked --extra dev packaging/build-appimage.sh
# -> build/Bandcamp-Player-x86_64.AppImage
```

The script runs PyInstaller, assembles an AppDir, bundles the VLC dependency closure, validates every VLC library dependency, collects license notices for every bundled native library, and packages the result with `appimagetool`. It decodes an MP3 fixture through the bundled VLC libraries before packaging.

The notice bundle goes to `usr/share/doc/bandcamp-player/`.
The release also attaches the third-party notices, source offer, and native library map.
The app shows the notices from **Help > Third-Party Licenses**.
License collection uses Debian package metadata, so the release build runs on Ubuntu.

Tag builds run lint and tests, check the package version against the tag, and then create the release. A manual release requires an existing tag. A manual branch build creates only the AppImage artifact.

## Project structure

```
├── main.py                      # entry point
├── bandcamp_player/
│   ├── assets/                 # window, tray, and AppImage icons
│   ├── licenses/               # notices, source offer, common license texts
│   ├── core/
│   │   ├── bandcamp_api.py      # Qt-free Bandcamp API client
│   │   ├── engine.py            # threaded data engine (Qt signals)
│   │   ├── controller.py        # UI <-> engine/player wiring
│   │   └── player.py            # libVLC audio player
│   └── ui/
│       ├── main_window.py       # window shell (search bar, player bar)
│       ├── views.py             # search/discography/tracklist views
│       ├── cards.py             # album cards + track rows
│       ├── image_loader.py      # cached async cover loading
│       └── theme.py             # dark stylesheet
├── packaging/
│   ├── AppDir/                  # AppRun + .desktop
│   ├── build-appimage.sh        # AppImage build script
│   ├── check-version.py         # tag and package version check
│   ├── collect-licenses.py      # native and Python notice collector
│   └── smoke-audio.sh           # bundled VLC MP3 decode check
├── tests/                       # pytest suite and fixtures
├── uv.lock                      # locked Python dependency graph
├── bandcamp.spec                # PyInstaller spec
└── .github/workflows/           # CI + release builds
```

## Testing

Install the locked development environment:

```bash
python -m pip install uv==0.9.15
uv sync --locked --extra dev
uv run --locked --extra dev pytest
```

The integration tests use real libVLC to decode the local MP3 fixture. MPRIS integration tests require a private D-Bus session:

```bash
BANDCAMP_MPRIS_INTEGRATION=1 dbus-run-session -- \
  uv run --locked --extra dev pytest tests/test_mpris_dbus.py
```

The API client is pure and Qt-free, so it is unit-tested with mocked HTTP responses. The network is not required. A subprocess test (`python -S`) enforces that the API client stays importable without Qt. Tests always use a temporary `XDG_CONFIG_HOME` and never write to developer settings.

## License

[MIT](LICENSE) © Aleksei Yerokhin
