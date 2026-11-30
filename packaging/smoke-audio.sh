#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
APPDIR="${PROJECT_DIR}/build/bandcamp-player.AppDir"
AUDIO_FILE="${1:-${PROJECT_DIR}/tests/fixtures/audio_smoke.mp3}"
PYTHON_BIN="${PYTHON:-python3}"

die() {
    echo "[ERROR] $*" >&2
    exit 1
}

[ -f "$AUDIO_FILE" ] || die "Audio fixture not found: ${AUDIO_FILE}"
[ -f "${APPDIR}/usr/lib/libvlc.so.5" ] || die "AppDir libvlc is missing."
[ -f "${APPDIR}/usr/lib/vlc/plugins/audio_output/libafile_plugin.so" ] || \
    die "AppDir file audio plugin is missing."

export LD_LIBRARY_PATH="${APPDIR}/usr/lib${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
export VLC_PLUGIN_PATH="${APPDIR}/usr/lib/vlc/plugins"
export PYTHON_VLC_LIB_PATH="${APPDIR}/usr/lib/libvlc.so.5"

"$PYTHON_BIN" - "$AUDIO_FILE" "$APPDIR" <<'PY'
import os
import sys
import tempfile
import time

import vlc

audio_file, appdir = sys.argv[1:3]
with tempfile.TemporaryDirectory(prefix="bandcamp-audio-smoke-") as temp_dir:
    output_file = os.path.join(temp_dir, "decoded.wav")
    instance = vlc.Instance(
        "--no-video",
        "--no-plugins-cache",
        "--ignore-config",
        "--aout=afile",
        f"--audiofile-file={output_file}",
        "--audiofile-wav",
    )
    player = instance.media_player_new()
    player.set_media(instance.media_new(audio_file))

    if player.play() == -1:
        raise SystemExit("VLC rejected MP3 playback.")

    deadline = time.monotonic() + 8
    state = player.get_state()
    while time.monotonic() < deadline:
        state = player.get_state()
        if state == vlc.State.Error:
            raise SystemExit("VLC reported a playback error.")
        if state in (vlc.State.Ended, vlc.State.Stopped):
            break
        time.sleep(0.05)

    length = player.get_length()
    with open("/proc/self/maps", encoding="utf-8") as maps:
        loaded_libraries = maps.read()
    bundled_vlc = f"{appdir}/usr/lib/libvlc.so.5" in loaded_libraries
    player.stop()
    player.release()
    instance.release()

    if os.path.isfile(output_file):
        with open(output_file, "rb") as decoded:
            header = decoded.read(12)
            output_size = os.path.getsize(output_file)
    else:
        header = b""
        output_size = 0

if length <= 0 or state != vlc.State.Ended:
    raise SystemExit(f"MP3 decode failed: state={state}, length={length}")
if header[:4] != b"RIFF" or header[8:12] != b"WAVE" or output_size <= 1000:
    raise SystemExit(f"VLC produced no valid WAV output: size={output_size}")
if not bundled_vlc:
    raise SystemExit("The process did not load the bundled libvlc.")

print(f"AUDIO SMOKE OK: decoded {length} ms to {output_size} bytes of WAV.")
PY
