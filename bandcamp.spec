# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import collect_all

curl_cffi_datas, curl_cffi_binaries, curl_cffi_hidden = collect_all('curl_cffi')

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=curl_cffi_binaries,
    datas=[
        ('bandcamp_player/assets', 'bandcamp_player/assets'),
        ('bandcamp_player/licenses', 'bandcamp_player/licenses'),
        *curl_cffi_datas,
    ],
    hiddenimports=[
        'PySide6.QtSvg',
        'PySide6.QtNetwork',
        *curl_cffi_hidden,
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'PySide6.QtQuick',
        'PySide6.QtQml',
        'PySide6.QtPdf',
        'PySide6.QtOpenGL',
    ],
    noarchive=False,
)

_QT_UNUSED_LIBRARIES = {
    'libQt6Quick.so.6',
    'libQt6Qml.so.6',
    'libQt6Pdf.so.6',
    'libQt6QmlModels.so.6',
    'libQt6QmlMeta.so.6',
    'libQt6QmlWorkerScript.so.6',
    'libQt6OpenGL.so.6',
}
_GTK_THEME_LIBRARIES = {
    'libqgtk3.so',
    'libgtk-3.so.0',
    'libgdk-3.so.0',
    'libpango-1.0.so.0',
    'libgdk_pixbuf-2.0.so.0',
    'libatk-bridge-2.0.so.0',
    'libatk-1.0.so.0',
    'libpangoft2-1.0.so.0',
    'libpangocairo-1.0.so.0',
    'libcairo-gobject.so.2',
}
a.binaries = [
    binary for binary in a.binaries
    if binary[0].rsplit('/', 1)[-1] not in _QT_UNUSED_LIBRARIES | _GTK_THEME_LIBRARIES
]
a.datas = [
    data for data in a.datas
    if '/translations/' not in data[0] or not data[0].endswith('.qm')
]

_STRIP_BINARIES = (
    'libvlc',
    'libvlccore',
    'libavcodec',
    'libavformat',
    'libavutil',
    'libswresample',
    'libswscale',
    'libfontconfig',
)
a.binaries = [b for b in a.binaries if not b[0].startswith(_STRIP_BINARIES)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='bandcamp-player',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='bandcamp_player/assets/icon.png',
)