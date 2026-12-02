# Source Code Offer

Bandcamp Player releases include LGPL and GPL components.
This notice gives source code access for those components.

## Written offer

The maintainer offers the corresponding source code for the LGPL and GPL
components in each release.

To request a source archive, open an issue at:

https://github.com/AlekseiYerokhin/bandcamp-player/issues

Include the release tag and the component name.
The maintainer will provide the source for at least three years after the
release date.

## Upstream source

- PySide6 and shiboken6: https://code.qt.io/cgit/pyside/pyside-setup.git/
- Qt 6.11.1: https://download.qt.io/official_releases/qt/6.11/6.11.1/single/
- VLC 3.0.16: https://download.videolan.org/pub/videolan/vlc/3.0.16/
- FFmpeg 4.4.2: https://ffmpeg.org/releases/ffmpeg-4.4.2.tar.xz
- Ubuntu package sources: https://launchpad.net/ubuntu/+source/vlc
- Ubuntu FFmpeg sources: https://launchpad.net/ubuntu/+source/ffmpeg
- python-vlc: https://github.com/oaubert/python-vlc
- PyInstaller: https://github.com/pyinstaller/pyinstaller

## Exact native sources

The release notice bundle includes `licenses/NATIVE_LIBRARIES.md`.
That file gives exact package versions and source package links for each
bundled native library.

## Relinking

The Qt, VLC, and FFmpeg libraries are dynamically linked.
The AppImage can be extracted, modified, and run again.
See `THIRD_PARTY_NOTICES.md` for the extraction and relinking steps.
