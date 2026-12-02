#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="${PROJECT_DIR}/build"
APPDIR="${BUILD_DIR}/bandcamp-player.AppDir"
ARCH="${ARCH:-x86_64}"
APPIMAGE_NAME="Bandcamp-Player-${ARCH}.AppImage"
NATIVE_SOURCE_MANIFEST="${BUILD_DIR}/native-library-sources.txt"
PYTHON_BIN="${PYTHON_BIN:-python}"

REQUIRED_VLC_PLUGINS=(
    "access/libhttp_plugin.so"
    "access/libhttps_plugin.so"
    "audio_filter/libaudio_format_plugin.so"
    "audio_mixer/libfloat_mixer_plugin.so"
    "audio_output/libalsa_plugin.so"
    "audio_output/libpulse_plugin.so"
    "codec/libavcodec_plugin.so"
    "codec/libmpg123_plugin.so"
    "demux/libavformat_plugin.so"
    "demux/libes_plugin.so"
    "misc/libgnutls_plugin.so"
    "packetizer/libpacketizer_mpegaudio_plugin.so"
)

OPTIONAL_VLC_PLUGINS=(
    "access/libaccess_concat_plugin.so"
    "access/libfilesystem_plugin.so"
    "audio_filter/libequalizer_plugin.so"
    "audio_filter/libsamplerate_plugin.so"
    "audio_filter/libscaletempo_plugin.so"
    "audio_output/libafile_plugin.so"
    "audio_output/libamem_plugin.so"
    "codec/liba52_plugin.so"
    "codec/libfaad_plugin.so"
    "codec/libflac_plugin.so"
    "codec/libopus_plugin.so"
    "codec/libvorbis_plugin.so"
    "demux/libadaptive_plugin.so"
    "demux/libflacsys_plugin.so"
    "demux/libmp3_plugin.so"
    "demux/libmp4_plugin.so"
    "demux/libogg_plugin.so"
    "demux/libsubtitle_plugin.so"
    "logger/libconsole_logger_plugin.so"
    "packetizer/libpacketizer_mpeg4audio_plugin.so"
    "spu/liblogo_plugin.so"
    "spu/libmarq_plugin.so"
    "spu/libsubsdelay_plugin.so"
    "video_filter/libadjust_plugin.so"
    "video_output/libvmem_plugin.so"
)

# Pinned appimagetool release + its expected sha256, so builds are reproducible
# and the downloaded tool is verified before execution (no unverified
# "continuous" builds from a moving target).
APPIMAGETOOL_VERSION="1.9.1"
APPIMAGETOOL_SHA256_x86_64="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log()  { echo -e "${GREEN}[INFO]${NC} $*"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $*"; }
err()  { echo -e "${RED}[ERROR]${NC} $*" >&2; exit 1; }

cleanup() {
    log "Cleaning previous build..."
    rm -rf "${BUILD_DIR}"
    rm -rf "${PROJECT_DIR}/dist"
}

check_deps() {
    log "Checking build dependencies..."
    local missing=()

    command -v pyinstaller &>/dev/null || missing+=("pyinstaller")
    command -v "$PYTHON_BIN" &>/dev/null || missing+=("$PYTHON_BIN")
    command -v wget &>/dev/null || command -v curl &>/dev/null || missing+=("wget or curl")
    command -v ldd &>/dev/null || missing+=("ldd")
    command -v readelf &>/dev/null || missing+=("readelf")
    command -v dpkg-query &>/dev/null || missing+=("dpkg-query")

    if [ ${#missing[@]} -gt 0 ]; then
        err "Missing tools: ${missing[*]}\nInstall with: pip install pyinstaller"
    fi

    local vlc_found
    vlc_found="$(ldconfig -p | grep "libvlc.so" || true)"
    if [ -z "$vlc_found" ]; then
        err "libvlc not found. Install with:\n  Debian/Ubuntu: sudo apt install libvlc-dev vlc-plugin-base\n  Arch: sudo pacman -S vlc\n  Fedora: sudo dnf install vlc"
    fi

    log "All dependencies OK."
}

find_vlc_paths() {
    local ld_output
    ld_output="$(ldconfig -p)"
    
    VLC_LIB_DIR="$(echo "$ld_output" | grep 'libvlc.so.5' | head -1 | awk '{print $NF}' | xargs dirname)"
    VLC_CORE_LIB="$(echo "$ld_output" | grep 'libvlccore.so' | head -1 | awk '{print $NF}')"
    VLC_PLUGINS_DIR=""

    for candidate in \
        "${VLC_LIB_DIR}/vlc/plugins" \
        "/usr/lib/x86_64-linux-gnu/vlc/plugins" \
        "/usr/lib/vlc/plugins" \
        "/usr/lib64/vlc/plugins"; do
        if [ -d "$candidate" ]; then
            VLC_PLUGINS_DIR="$candidate"
            break
        fi
    done

    if [ -z "$VLC_LIB_DIR" ] || [ ! -d "$VLC_LIB_DIR" ]; then
        err "Cannot find libvlc.so.5"
    fi
    if [ -z "$VLC_PLUGINS_DIR" ]; then
        err "Cannot find the VLC plugins directory."
    fi

    log "VLC lib dir:     ${VLC_LIB_DIR}"
    log "VLC core lib:    ${VLC_CORE_LIB}"
    log "VLC plugins dir: ${VLC_PLUGINS_DIR:-not found}"
}

run_pyinstaller() {
    log "Running PyInstaller..."
    cd "$PROJECT_DIR"
    pyinstaller bandcamp.spec --clean --noconfirm
    log "PyInstaller done."
}

is_system_library() {
    case "$1" in
        linux-vdso.so.* | ld-linux*.so.* | libc.so.* | libm.so.* | \
        libdl.so.* | libpthread.so.* | librt.so.* | libresolv.so.* | \
        libutil.so.* | libnss_*.so.* | libanl.so.* | libmvec.so.*)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

copy_vlc_plugin() {
    local relative="$1"
    local required="$2"
    local source="${VLC_PLUGINS_DIR}/${relative}"
    local destination="${APPDIR}/usr/lib/vlc/plugins/${relative}"

    if [ ! -f "$source" ]; then
        if [ "$required" = "required" ]; then
            err "Required VLC plugin is missing: ${relative}"
        fi
        warn "Optional VLC plugin is missing: ${relative}"
        return 0
    fi

    mkdir -p "$(dirname "$destination")"
    cp -L "$source" "$destination" || err "Cannot copy VLC plugin: ${relative}"
    record_native_source "usr/lib/vlc/plugins/${relative}" "$source"
}

record_native_source() {
    local relative="$1"
    local source
    source="$(readlink -f "$2")"
    printf '%s|%s\n' "$relative" "$source" >> "${NATIVE_SOURCE_MANIFEST}"
}

copy_vlc_plugins() {
    log "Copying VLC plugins..."
    local plugin

    for plugin in "${REQUIRED_VLC_PLUGINS[@]}"; do
        copy_vlc_plugin "$plugin" "required"
    done
    for plugin in "${OPTIONAL_VLC_PLUGINS[@]}"; do
        copy_vlc_plugin "$plugin" "optional"
    done
}

bundle_vlc_library_closure() {
    log "Bundling the VLC library closure..."

    local -A copied=()
    local binary line name path
    while IFS= read -r -d '' binary; do
        while IFS= read -r line; do
            if [[ "$line" == *"not found"* ]]; then
                err "Host dependency is unresolved for ${binary}: ${line}"
            fi
            if [[ "$line" != *"=>"* ]]; then
                continue
            fi

            name="$(awk '{print $1}' <<< "$line")"
            path="$(awk '{print $3}' <<< "$line")"
            if is_system_library "$name"; then
                continue
            fi
            if [ -n "${copied[$name]:-}" ]; then
                continue
            fi

            copied[$name]="$path"
            cp -L "$path" "${APPDIR}/usr/lib/${name}" || \
                err "Cannot bundle library: ${name} from ${path}"
            record_native_source "usr/lib/${name}" "$path"
        done < <(ldd "$binary" 2>/dev/null || true)
    done < <(
        find "${APPDIR}/usr/lib" -maxdepth 1 -type f -name 'libvlc*.so*' -print0
        find "${APPDIR}/usr/lib/vlc/plugins" -type f -name '*.so' -print0
    )

    log "Bundled ${#copied[@]} VLC dependency libraries."
}

validate_vlc_library_closure() {
    log "Validating VLC library dependencies..."

    local binary needed checked=0
    while IFS= read -r -d '' binary; do
        while IFS= read -r needed; do
            if [ -z "$needed" ] || is_system_library "$needed"; then
                continue
            fi
            if [ ! -f "${APPDIR}/usr/lib/${needed}" ]; then
                err "Missing ${needed}, required by ${binary#"${APPDIR}/"}"
            fi
            checked=$((checked + 1))
        done < <(readelf -d "$binary" | awk -F'[][]' '/NEEDED/ {print $2}')
    done < <(
        find "${APPDIR}/usr/lib" -maxdepth 1 -type f -name '*.so*' -print0
        find "${APPDIR}/usr/lib/vlc/plugins" -type f -name '*.so' -print0
    )

    log "Validated ${checked} VLC library dependencies."
}

collect_license_notices() {
    log "Collecting license notices..."
    "$PYTHON_BIN" "${SCRIPT_DIR}/collect-licenses.py" \
        --project "${PROJECT_DIR}" \
        --appdir "${APPDIR}" \
        --manifest "${NATIVE_SOURCE_MANIFEST}" || \
        err "Cannot collect license notices."
}

validate_license_notices() {
    log "Validating license notices..."
    local docdir="${APPDIR}/usr/share/doc/bandcamp-player"

    for file in LICENSE THIRD_PARTY_NOTICES.md SOURCE_OFFER.md \
        PYTHON_PACKAGES.md NATIVE_LIBRARIES.md native-libraries.tsv; do
        if [ ! -f "${docdir}/${file}" ]; then
            err "Missing license notice file: ${file}"
        fi
    done

    if [ -n "$(find "${docdir}/licenses" -type f -print -quit)" ]; then
        log "License notices validated."
        return
    fi
    err "No third-party license texts were collected."
}

build_appdir() {
    log "Building AppDir..."

    mkdir -p "${APPDIR}/usr/bin"
    mkdir -p "${APPDIR}/usr/lib"
    mkdir -p "${APPDIR}/usr/lib/vlc/plugins"
    mkdir -p "${APPDIR}/usr/share/applications"
    mkdir -p "${APPDIR}/usr/share/icons/hicolor/256x256/apps"

    : > "${NATIVE_SOURCE_MANIFEST}"

    cp "${PROJECT_DIR}/dist/bandcamp-player" "${APPDIR}/usr/bin/bandcamp-player"
    chmod +x "${APPDIR}/usr/bin/bandcamp-player"

    local vlc_lib
    while IFS= read -r -d '' vlc_lib; do
        cp -L "$vlc_lib" "${APPDIR}/usr/lib/"
        record_native_source "usr/lib/$(basename "$vlc_lib")" "$vlc_lib"
    done < <(find "${VLC_LIB_DIR}" -maxdepth 1 -name "libvlc.so*" -print0)
    if [ -n "$VLC_CORE_LIB" ] && [ -f "$VLC_CORE_LIB" ]; then
        cp -L "$VLC_CORE_LIB" "${APPDIR}/usr/lib/"
        record_native_source "usr/lib/$(basename "$VLC_CORE_LIB")" "$VLC_CORE_LIB"
    fi

    copy_vlc_plugins
    bundle_vlc_library_closure
    validate_vlc_library_closure
    collect_license_notices
    validate_license_notices

    if [ -f "${PROJECT_DIR}/bandcamp_player/assets/icon32.png" ]; then
        cp "${PROJECT_DIR}/bandcamp_player/assets/icon32.png" "${APPDIR}/bandcamp-player.png"
    elif [ -f "${PROJECT_DIR}/bandcamp_player/assets/icon.png" ]; then
        cp "${PROJECT_DIR}/bandcamp_player/assets/icon.png" "${APPDIR}/bandcamp-player.png"
    fi

    if [ -f "${PROJECT_DIR}/bandcamp_player/assets/icon.png" ]; then
        cp "${PROJECT_DIR}/bandcamp_player/assets/icon.png" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/bandcamp-player.png"
    fi

    cp "${SCRIPT_DIR}/AppDir/bandcamp.desktop" "${APPDIR}/bandcamp-player.desktop"
    cp "${SCRIPT_DIR}/AppDir/bandcamp.desktop" "${APPDIR}/usr/share/applications/bandcamp-player.desktop"

    cp "${SCRIPT_DIR}/AppDir/AppRun" "${APPDIR}/AppRun"
    chmod +x "${APPDIR}/AppRun"

    if [ -f "${APPDIR}/bandcamp-player.png" ]; then
        ln -sf bandcamp-player.png "${APPDIR}/.DirIcon"
    fi

    log "AppDir built at: ${APPDIR}"
}

download_appimagetool() {
    local tool_path="${BUILD_DIR}/appimagetool"
    if [ -f "$tool_path" ]; then
        echo "$tool_path"
        return
    fi

    local expected_sha
    expected_sha="${APPIMAGETOOL_SHA256_x86_64}"
    if [ "$ARCH" != "x86_64" ]; then
        err "Only x86_64 is supported (no pinned appimagetool checksum for ${ARCH})."
    fi

    local url="https://github.com/AppImage/appimagetool/releases/download/${APPIMAGETOOL_VERSION}/appimagetool-${ARCH}.AppImage"
    log "Downloading appimagetool ${APPIMAGETOOL_VERSION}..." >&2

    if command -v wget &>/dev/null; then
        wget -q -O "$tool_path" "$url"
    else
        curl -sL -o "$tool_path" "$url"
    fi

    log "Verifying appimagetool sha256..." >&2
    local actual_sha
    actual_sha="$(sha256sum "$tool_path" | awk '{print $1}')"
    if [ "$actual_sha" != "$expected_sha" ]; then
        rm -f "$tool_path"
        err "appimagetool checksum mismatch (got ${actual_sha}, expected ${expected_sha})"
    fi

    chmod +x "$tool_path"
    echo "$tool_path"
}

create_appimage() {
    log "Creating AppImage..."
    local appimagetool
    appimagetool="$(download_appimagetool)"

    cd "$BUILD_DIR"
    ARCH="${ARCH}" "$appimagetool" "${APPDIR}" "${APPIMAGE_NAME}"

    log "AppImage created: ${BUILD_DIR}/${APPIMAGE_NAME}"
    log "Size: $(du -sh "${BUILD_DIR}/${APPIMAGE_NAME}" | cut -f1)"
}

print_summary() {
    echo ""
    log "========================================="
    log "  Build complete!"
    log "  Output: ${BUILD_DIR}/${APPIMAGE_NAME}"
    log "========================================="
    echo ""
    log "To run:    ./${BUILD_DIR##${PROJECT_DIR}/}/${APPIMAGE_NAME}"
    log "To install: mv ${APPIMAGE_NAME} ~/Applications/"
    echo ""
}

main() {
    log "Building Bandcamp Player AppImage"
    log "Project dir: ${PROJECT_DIR}"
    log "Architecture: ${ARCH}"

    cleanup
    check_deps
    find_vlc_paths
    run_pyinstaller
    build_appdir
    create_appimage
    print_summary
}

main "$@"
