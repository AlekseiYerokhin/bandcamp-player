import time

import pytest

pytest.importorskip("PySide6.QtCore")


def test_stale_search_response_is_dropped(monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from bandcamp_player.core.engine import BandcampEngine

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = BandcampEngine()
    emitted = []

    def fake_search(query, include_tracks=False):
        if query == "slow":
            time.sleep(0.3)
            return [{"type": "album", "title": "slow"}]
        return [{"type": "album", "title": "fast"}]

    monkeypatch.setattr(engine._api, "search", fake_search)
    engine.search_results_ready.connect(
        lambda ok, data, err, navigation_id: emitted.append((ok, data))
    )

    engine.search("slow")  # id 1, completes last
    engine.search("fast")  # id 2, completes first

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    assert emitted == [(True, [{"type": "album", "title": "fast"}])]


def test_stale_album_response_is_dropped(monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from bandcamp_player.core.engine import BandcampEngine

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = BandcampEngine()
    emitted = []

    def fake_tralbum(band_id, tralbum_id, tralbum_type="a"):
        if tralbum_id == 1:
            time.sleep(0.3)
            return {"title": "slow"}
        return {"title": "fast"}

    monkeypatch.setattr(engine._api, "tralbum_details", fake_tralbum)
    engine.album_data_ready.connect(
        lambda ok, data, err, navigation_id: emitted.append((ok, data.get("title")))
    )

    engine.get_album_data(1, 1, "a")  # id 1, completes last
    engine.get_album_data(1, 2, "a")  # id 2, completes first

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    assert emitted == [(True, "fast")]


def test_stale_cross_type_response_is_dropped(monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from bandcamp_player.core.engine import BandcampEngine

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = BandcampEngine()
    emitted = []

    def fake_search(query, include_tracks=False):
        time.sleep(0.3)
        return [{"type": "album", "title": "slow"}]

    def fake_band(band_id):
        return {"name": "fast artist"}

    monkeypatch.setattr(engine._api, "search", fake_search)
    monkeypatch.setattr(engine._api, "band_details", fake_band)
    engine.search_results_ready.connect(
        lambda ok, data, err, navigation_id: emitted.append(
            ("search", data, navigation_id)
        )
    )
    engine.artist_data_ready.connect(
        lambda ok, data, err, navigation_id: emitted.append(
            ("artist", data, navigation_id)
        )
    )

    engine.search("slow", navigation_id=10)  # completes last
    engine.get_artist_data(7, navigation_id=11)  # completes first

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    assert emitted == [("artist", {"name": "fast artist"}, 11)]


def test_album_refresh_uses_separate_signal(monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from bandcamp_player.core.engine import BandcampEngine

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = BandcampEngine()
    album_emitted = []
    refresh_emitted = []

    def fake_tralbum(band_id, tralbum_id, tralbum_type="a"):
        return {"title": "fresh"}

    monkeypatch.setattr(engine._api, "tralbum_details", fake_tralbum)
    engine.album_data_ready.connect(
        lambda ok, data, err, request_id: album_emitted.append(data)
    )
    engine.album_refresh_ready.connect(
        lambda ok, data, err, request_id: refresh_emitted.append((data, request_id))
    )

    engine.refresh_album_data(1, 2, "a", request_id=7)

    deadline = time.monotonic() + 2
    while not refresh_emitted and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    assert album_emitted == []
    assert refresh_emitted == [({"title": "fresh"}, 7)]


def test_search_failure_carries_error_message(monkeypatch):
    from PySide6.QtCore import QCoreApplication

    from bandcamp_player.core.bandcamp_api import BandcampAPIError
    from bandcamp_player.core.engine import BandcampEngine

    app = QCoreApplication.instance() or QCoreApplication([])
    engine = BandcampEngine()
    emitted = []

    def fail_search(query, include_tracks=False):
        raise BandcampAPIError("HTTP 503")

    monkeypatch.setattr(engine._api, "search", fail_search)
    engine.search_results_ready.connect(
        lambda ok, data, err, navigation_id: emitted.append((ok, data, err))
    )

    engine.search("x")

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)

    assert emitted == [(False, [], "HTTP 503")]
