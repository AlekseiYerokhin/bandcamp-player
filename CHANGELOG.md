# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.1] - 2026-12-08

### Added

- Session restore for the last album, track, and position.
- Third-party license notices in the AppImage.

### Changed

- Reduce the AppImage by excluding unused Qt modules, the optional GTK theme,
  and Qt translations.

### Fixed

- Back navigation after session restore returns to the correct artist view.
- Sanitize the AppRun library search path.
- Accept the release tag name during tag pushes.

## [0.3.0] - 2026-11-30

### Added

- Persistent error views with Retry actions for search, artist, and album
  requests.
- Accessible names, tooltips, and dynamic state names for playback controls
  and track rows.
- A complete VLC dependency closure in the AppImage.
- A required VLC plugin manifest and a library dependency validation step.
- A real MP3 decode smoke test for bundled VLC libraries.
- Real libVLC, private D-Bus MPRIS, and image reply integration tests.
- A locked `uv` development environment and tag version checks.
- Deterministic CI and release environments from `uv.lock`.

### Changed

- Search, artist, and album requests share one navigation generation.
- The playback queue stores its album metadata.
- Queue refreshes use a separate request path with one retry for each track.
- Playback state and the position timer use libVLC events.
- MPRIS now validates track seeks, clamps positions, reports `Stopped`, and
  shuts down cleanly.
- MPRIS and UI volume stay synchronized in both directions.
- Image cancellation is scoped to each view.
- Loading views appear before network responses arrive.
- The API client validates HTTP status and payload types.
- Release tags require lint, tests, and a version check.
- Manual releases require an existing tag.

### Fixed

- Overlapping cards in responsive grids.
- Stale navigation responses that replaced newer views.
- Stale stream URLs replaced by list position.
- Queue state and metadata corruption from unavailable tracks.
- Mute state after a manual nonzero volume change.
- Stale album and artist artwork after failed image loads.
- HTTP error bodies accepted as successful API responses.
- Icon assets missing from installed packages.

## [0.2.1] - 2026-11-12

### Fixed

- **Restored Bandcamp access.** Fastly now challenges the newest Chrome TLS
  fingerprint (`chrome150`). The client tries a list of known-good
  fingerprints and caches the first one that returns JSON.

## [0.2.0] - 2026-10-12

### Changed

- **Fixed Bandcamp access** — Bandcamp's Fastly CDN now gates the mobile JSON API
  by TLS fingerprint (JA3/JA4). Switched the API transport from stdlib `urllib`
  to `curl_cffi` with Chrome TLS impersonation, restoring search, artist, and
  album playback without an embedded browser.
- **Playback survives browsing** — the playing queue is a separate
  `PlaybackQueue`; opening another album no longer hijacks what's playing.
  Stale stream-token failures re-fetch the album and retry once.
- **Real navigation stack** — Back now returns correctly from album/artist
  pages instead of relying on a single `_last_view` flag.
- **MPRIS completeness** — 64-bit positions (SetPosition past ~35 min no longer
  overflows), dynamic CanGoNext/CanGoPrevious, `Rate`/`Seeked` support, and the
  command dispatch refactored to a handler map.
- Better in-app feedback — loading/no-result placeholders, non-streamable
  tracks disabled, click-to-seek on the progress bar, volume-icon mute,
  keyboard-accessible cards.
- Engineering cleanup — thread-pooled engine, split UI modules, `QPixmapCache`
  for covers, timeout retries, single dependency source in `pyproject.toml`.

### Added

- Contract tests on recorded real Bandcamp API responses
- CI hardening — coverage gate, pip cache, reusable AppImage build workflow,
  pinned appimagetool with sha256 verification, live-API smoke test in the
  bundled AppImage
- Branch protection on `main` (required status checks, no direct pushes)

## [0.1.0] - 2026-09-23

First release.

### Added

- Bandcamp search (artists, albums, tracks) via the mobile JSON API — no
  embedded browser, no scraping
- Artist pages with bio, photo, and full discography
- Album / track pages with tracklist, durations, and cover art
- Streaming playback with play/pause, next/previous, millisecond-accurate
  seek, volume, and elapsed/total time
- Auto-advance through an album, driven by libVLC end-of-track events
- MPRIS integration — system media keys and desktop playback controls (Linux)
- Back navigation that remembers whether you came from search or an artist page
- Keyboard shortcuts, system tray support, and persisted settings
- Dark, native-feeling Qt theme
- Visible errors — failures show in a status bar and are written to a log
- Single-file AppImage — no installation, no system Python required

### Changed

- Rewrote the data layer from QtWebEngine DOM scraping to Bandcamp's
  undocumented mobile JSON API (AppImage: 183 MB → 65 MB, several times
  faster fetches)
- Moved from a polling timer to libVLC events for track-end detection and
  error reporting

### Security

- MIT license, © Aleksei Yerokhin

[0.1.0]: https://github.com/AlekseiYerokhin/bandcamp-player/releases/tag/v0.1.0