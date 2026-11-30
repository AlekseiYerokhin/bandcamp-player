import os
import subprocess
import time

import pytest

from bandcamp_player.mpris import OBJECT_PATH, SERVICE_NAME, MprisService

pytestmark = pytest.mark.skipif(
    os.environ.get("BANDCAMP_MPRIS_INTEGRATION") != "1",
    reason="Set BANDCAMP_MPRIS_INTEGRATION=1 and use a private D-Bus session.",
)


def gdbus(*args):
    return subprocess.run(
        ["gdbus", "call", "--session", "--dest", SERVICE_NAME,
         "--object-path", OBJECT_PATH, "--method", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def test_private_bus_position_and_shutdown():
    from PySide6.QtCore import QCoreApplication

    app = QCoreApplication.instance() or QCoreApplication([])
    service = MprisService()
    positions = []
    service.set_position_requested.connect(
        lambda track_id, position: positions.append((track_id, position))
    )
    service.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not service._ready:
        app.processEvents()
        time.sleep(0.02)
    assert service._ready, service._error

    service.set_track(
        "Chamber",
        artist="Chamber",
        album="A Love To Kill For",
        duration_ms=70000,
    )
    status = gdbus(
        "org.freedesktop.DBus.Properties.Get",
        "org.mpris.MediaPlayer2.Player",
        "PlaybackStatus",
    )
    assert "Playing" in status

    track_id = service._track_id
    gdbus(
        "org.mpris.MediaPlayer2.Player.SetPosition",
        track_id,
        "5000000",
    )
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and not positions:
        app.processEvents()
        time.sleep(0.02)
    assert positions == [(track_id, 5000000)]

    service.stop()
    assert service._thread.is_alive() is False
