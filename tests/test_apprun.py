import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
APPRUN = ROOT / "packaging" / "AppDir" / "AppRun"


def make_appdir(tmp_path):
    appdir = tmp_path / "app"
    binary = appdir / "usr" / "bin" / "bandcamp-player"
    binary.parent.mkdir(parents=True)
    shutil.copy2(APPRUN, appdir / "AppRun")
    binary.write_text('#!/bin/sh\nprintf "%s\\n" "$LD_LIBRARY_PATH"\n')
    binary.chmod(0o755)
    (appdir / "AppRun").chmod(0o755)
    return appdir


def run_apprun(appdir, ld_library_path=None):
    env = os.environ.copy()
    env.pop("LD_LIBRARY_PATH", None)
    if ld_library_path is not None:
        env["LD_LIBRARY_PATH"] = ld_library_path
    result = subprocess.run(
        [str(appdir / "AppRun")],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.stdout.strip().split(":")


def test_apprun_unset_library_path_has_no_empty_entry(tmp_path):
    appdir = make_appdir(tmp_path)
    entries = run_apprun(appdir)
    assert entries == [str(appdir / "usr" / "lib")]


def test_apprun_empty_library_path_has_no_empty_entry(tmp_path):
    appdir = make_appdir(tmp_path)
    entries = run_apprun(appdir, "")
    assert entries == [str(appdir / "usr" / "lib")]


def test_apprun_preserves_absolute_library_paths(tmp_path):
    appdir = make_appdir(tmp_path)
    entries = run_apprun(appdir, "/opt/example/lib:/usr/local/lib")
    assert entries == [
        str(appdir / "usr" / "lib"),
        "/opt/example/lib",
        "/usr/local/lib",
    ]


def test_apprun_removes_empty_relative_and_duplicate_entries(tmp_path):
    appdir = make_appdir(tmp_path)
    bundled = str(appdir / "usr" / "lib")
    entries = run_apprun(appdir, f":.:relative:{bundled}::/opt/example/lib:")
    assert entries == [bundled, "/opt/example/lib"]
    assert "" not in entries
