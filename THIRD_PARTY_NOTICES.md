# Third-Party Notices

Bandcamp Player is distributed under the MIT License in `LICENSE`.

The AppImage bundles third-party software. This file lists the main components.
The AppImage also contains generated exact mappings:

- `licenses/PYTHON_PACKAGES.md` lists Python distributions and license files.
- `licenses/NATIVE_LIBRARIES.md` maps each bundled native library to its source
  package, version, license, and source URL.
- `licenses/common/` contains full common license texts.
- `licenses/python/` contains license files from Python distributions.
- `licenses/native/` contains copyright and license files from native packages.
- `SOURCE_OFFER.md` gives source code availability and contact information.

## Main components

| Component | Version | License | Source |
|---|---|---|---|
| Bandcamp Player | release version | MIT | https://github.com/AlekseiYerokhin/bandcamp-player |
| Python | 3.10 | PSF-2.0 | https://www.python.org/ |
| PySide6 | 6.11.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| shiboken6 | 6.11.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | https://code.qt.io/cgit/pyside/pyside-setup.git/ |
| Qt | 6.11.1 | LGPL-3.0-only OR GPL-3.0-only OR commercial | https://download.qt.io/official_releases/qt/6.11/ |
| libVLC | 3.0.16 | LGPL-2.1-or-later | https://www.videolan.org/vlc/download-sources.html |
| VLC plugins | 3.0.16 | LGPL-2.1-or-later and GPL-2.0-or-later | https://www.videolan.org/vlc/download-sources.html |
| FFmpeg libraries | 4.4.2 Ubuntu package | LGPL-2.1-or-later and GPL-2.0-or-later or GPL-3.0-or-later | https://ffmpeg.org/releases/ |
| python-vlc | 3.0.21203 | LGPL-2.1-or-later | https://github.com/oaubert/python-vlc |
| dbus-next | 0.2.3 | MIT | https://github.com/altdesktop/python-dbus-next |
| curl_cffi | 0.16.3 | MIT | https://github.com/lexiforest/curl_cffi |
| cffi | 2.1.1 | MIT-0 | https://github.com/python-cffi/cffi |
| pycparser | 3.11 | BSD-3-Clause | https://github.com/eliben/pycparser |
| certifi | current lock version | MPL-2.0 | https://github.com/certifi/python-certifi |
| typing_extensions | current lock version | PSF-2.0 | https://github.com/python/typing_extensions |
| PyInstaller bootloader | 6.22.2 | GPL-2.0-or-later with bootloader exception | https://github.com/pyinstaller/pyinstaller |
| AppImage runtime | appimagetool 1.9.1 | See AppImage project | https://github.com/AppImage/AppImageKit |

Exact versions for Python distributions come from `uv.lock`.
Exact versions for native packages come from the build environment.

## Qt and PySide6

The AppImage uses the LGPL-3.0 option for PySide6, shiboken6, and Qt.
These libraries remain dynamically linked.

You can extract the AppImage with:

```bash
./Bandcamp-Player-x86_64.AppImage --appimage-extract
```

You can replace a shared library in `squashfs-root/usr/lib` and start the app
with `squashfs-root/AppRun`.
The build scripts and dependency lock are in the Bandcamp Player source tree.

## VLC and FFmpeg

The AppImage bundles unmodified Ubuntu packages for VLC and FFmpeg.
The Ubuntu copyright files contain the exact file-level licenses.
They are copied to `licenses/native/`.

Some GPL components require corresponding source.
See `SOURCE_OFFER.md` for source locations and contact information.

## System libraries

The build copies the non-system VLC dependency closure into `usr/lib`.
The generated `licenses/NATIVE_LIBRARIES.md` lists every copied library.
Do not remove that mapping file from the package.
