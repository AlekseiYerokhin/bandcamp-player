import os
import time

import pytest
import vlc

pytest.importorskip("PySide6.QtCore")

AUDIO_FILE = os.path.join(os.path.dirname(__file__), "fixtures", "audio_smoke.mp3")


def test_real_vlc_decodes_mp3(tmp_path):
    output_file = tmp_path / "decoded.wav"
    instance = vlc.Instance(
        "--no-video",
        "--no-plugins-cache",
        "--ignore-config",
        "--aout=afile",
        f"--audiofile-file={output_file}",
        "--audiofile-wav",
    )
    if instance is None:
        pytest.skip("libVLC is not available")
    player = instance.media_player_new()
    player.set_media(instance.media_new(AUDIO_FILE))
    assert player.play() != -1

    deadline = time.monotonic() + 8
    state = player.get_state()
    while time.monotonic() < deadline:
        state = player.get_state()
        if state in (vlc.State.Ended, vlc.State.Error):
            break
        time.sleep(0.05)

    length = player.get_length()
    player.stop()
    player.release()
    instance.release()

    assert state == vlc.State.Ended
    assert length > 0
    assert output_file.is_file()
    assert output_file.stat().st_size > 1000
    assert output_file.read_bytes()[:4] == b"RIFF"
