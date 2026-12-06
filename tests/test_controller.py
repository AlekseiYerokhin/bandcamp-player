"""Controller tests with faked engine/player — no network, no libVLC."""

import pytest
from PySide6.QtCore import QObject, Signal

from bandcamp_player.ui.main_window import MainWindow


class FakeEngine(QObject):
    search_results_ready = Signal(bool, list, str, int)
    album_data_ready = Signal(bool, dict, str, int)
    album_refresh_ready = Signal(bool, dict, str, int)
    artist_data_ready = Signal(bool, dict, str, int)

    def __init__(self):
        super().__init__()
        self.searches = []
        self.search_navigation_ids = []
        self.artist_calls = []
        self.artist_navigation_ids = []
        self.album_calls = []
        self.album_navigation_ids = []
        self.refresh_calls = []
        self.refresh_request_ids = []
        self.cleaned_up = False

    def search(self, query, navigation_id=None):
        self.searches.append(query)
        self.search_navigation_ids.append(navigation_id)

    def get_artist_data(self, band_id, navigation_id=None):
        self.artist_calls.append(band_id)
        self.artist_navigation_ids.append(navigation_id)

    def get_album_data(
        self,
        band_id,
        tralbum_id,
        tralbum_type="a",
        navigation_id=None,
    ):
        self.album_calls.append((band_id, tralbum_id, tralbum_type))
        self.album_navigation_ids.append(navigation_id)

    def refresh_album_data(
        self,
        band_id,
        tralbum_id,
        tralbum_type="a",
        request_id=None,
    ):
        self.refresh_calls.append((band_id, tralbum_id, tralbum_type))
        self.refresh_request_ids.append(request_id)

    def cleanup(self):
        self.cleaned_up = True


class FakePlayer(QObject):
    position_changed = Signal(int)
    playback_state_changed = Signal(int)
    track_ended = Signal()
    playback_error = Signal()

    def __init__(self):
        super().__init__()
        self.volume = None
        self.url = None
        self.start_ms = None
        self._playing = False
        self._time = 0
        self._length = 0
        self.load_result = True
        self.play_result = True
        self.cleaned_up = False

    def set_volume(self, volume):
        self.volume = volume

    def load_and_play(self, url, start_ms=None):
        self.url = url
        self.start_ms = start_ms
        self._playing = self.load_result
        return self.load_result

    def play(self):
        self._playing = self.play_result
        return self.play_result

    def pause(self):
        self._playing = False

    def stop(self):
        self._playing = False

    def set_position(self, ms):
        self._time = ms

    def is_playing(self):
        return self._playing

    def get_length(self):
        return self._length

    def get_time(self):
        return self._time

    def cleanup(self):
        self.cleaned_up = True


@pytest.fixture
def window(qtbot):
    return MainWindow()


@pytest.fixture
def harness(window, qtbot):
    from bandcamp_player.core.controller import Controller

    engine = FakeEngine()
    player = FakePlayer()
    controller = Controller(window, engine=engine, player=player)
    return controller, engine, player, window


def test_search_routes_to_engine(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_search_requested("Chamber")
    assert engine.searches == ["Chamber"]
    assert ctrl._nav_stack == ["search"]
    assert win.stacked_widget.currentWidget() is win.search_results_widget
    assert "Searching" in win.results_layout.itemAt(0).widget().text()


def test_artist_click_shows_loading_view(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_artist_clicked(5)
    assert engine.artist_calls == [5]
    assert win.stacked_widget.currentWidget() is win.artist_discography_widget
    assert "Loading discography" in win.discography_layout.itemAt(0).widget().text()


def test_album_click_shows_loading_view(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    assert engine.album_calls == [(1, 2, "a")]
    assert win.stacked_widget.currentWidget() is win.tracklist_widget
    assert "Loading tracklist" in win.tracklist_layout.itemAt(0).widget().text()


def test_artist_click_fetches_discography(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_artist_clicked(4199458029)
    assert engine.artist_calls == [4199458029]

    ctrl._on_artist_data(True, {
        "name": "Chamber",
        "image_url": "",
        "albums": [{"title": "Tears of Joy", "item_id": 1, "item_type": "album", "image_url": ""}],
    }, "")
    assert ctrl._nav_stack[-1] == "artist"
    assert win.discography_layout.count() == 1


def test_album_flow_and_track_play(harness):
    ctrl, engine, player, win = harness
    ctrl._on_artist_clicked(4199458029)
    ctrl._on_album_clicked(4199458029, 609345249, "a")
    assert engine.album_calls == [(4199458029, 609345249, "a")]

    ctrl._on_album_data(True, {
        "title": "A Love To Kill For",
        "art_id": 1,
        "tracks": [
            {"track_id": 11, "title": "Chamber", "duration": 70000, "url": "https://stream/1"},
            {"track_id": 22, "title": "Retribution", "duration": 137000, "url": "https://stream/2"},
        ],
    }, "")
    assert len(ctrl._view_tracks) == 2
    assert ctrl._view_tracks[0]["track_id"] == 11
    assert win.tracklist_layout.count() == 2

    ctrl._play_track(1)
    assert ctrl._queue.index == 1
    assert ctrl._queue.current()["track_id"] == 22
    assert player.url == "https://stream/2"


def test_stale_cross_type_responses_do_not_change_views(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_search_requested("old query")
    search_navigation_id = engine.search_navigation_ids[-1]
    ctrl._on_artist_clicked(1)
    artist_navigation_id = engine.artist_navigation_ids[-1]
    ctrl._on_album_clicked(2, 3, "a")
    album_navigation_id = engine.album_navigation_ids[-1]
    assert (search_navigation_id, artist_navigation_id, album_navigation_id) == (1, 2, 3)

    ctrl._on_album_data(True, {
        "title": "Current album",
        "tracks": [],
    }, "", album_navigation_id)
    ctrl._on_search_results(True, [
        {"type": "album", "title": "Old result", "artist": "Old",
         "band_id": 1, "id": 2, "image_url": "", "url": ""},
    ], "", search_navigation_id)
    ctrl._on_artist_data(True, {
        "name": "Old artist",
        "image_url": "",
        "albums": [{"title": "Old album", "item_id": 1, "item_type": "album"}],
    }, "", artist_navigation_id)

    assert ctrl._nav_stack[-1] == "album"
    assert win.stacked_widget.currentWidget() is win.tracklist_widget
    assert win.album_title_label.text() == "Current album"
    assert win.results_layout.count() == 1
    assert "Searching" in win.results_layout.itemAt(0).widget().text()
    assert win.artist_name_label.text() == "Artist Name"


def test_back_drops_pending_artist_response(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_artist_clicked(1)
    navigation_id = engine.artist_navigation_ids[-1]
    ctrl._on_back()

    ctrl._on_artist_data(True, {
        "name": "Late artist",
        "image_url": "",
        "albums": [],
    }, "", navigation_id)

    assert ctrl._nav_stack == ["search"]
    assert win.stacked_widget.currentWidget() is win.search_results_widget
    assert win.artist_name_label.text() == "Artist Name"


def test_back_navigation_uses_stack(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_artist_clicked(1)
    ctrl._on_artist_data(True, {"name": "A", "image_url": "", "albums": []}, "")
    assert ctrl._nav_stack[-1] == "artist"
    ctrl._on_back()
    assert ctrl._nav_stack == ["search"]
    assert win.stacked_widget.currentWidget() == win.search_results_widget


def test_back_from_album_goes_to_artist(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_artist_clicked(1)
    ctrl._on_artist_data(True, {"name": "A", "image_url": "", "albums": []}, "")
    ctrl._on_album_data(True, {"title": "X", "tracks": []}, "")
    assert ctrl._nav_stack[-1] == "album"
    ctrl._on_back()
    assert ctrl._nav_stack[-1] == "artist"
    assert win.stacked_widget.currentWidget() == win.artist_discography_widget


def test_browsing_album_does_not_disturb_playback(harness):
    ctrl, _engine, player, win = harness
    ctrl._on_album_data(True, {
        "title": "A",
        "artist": "Artist A",
        "art_id": 1,
        "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": "u2"},
        ],
    }, "")
    ctrl._play_track(0)
    assert player.url == "u1"
    ctrl._on_album_data(True, {
        "title": "B",
        "artist": "Artist B",
        "art_id": 2,
        "tracks": [
            {"title": "x", "duration": 1000, "url": "x1"},
        ],
    }, "")
    assert ctrl._queue.index == 0
    assert ctrl._queue.current()["url"] == "u1"
    ctrl._on_track_ended()
    assert ctrl._queue.index == 1
    assert player.url == "u2"
    assert ctrl._queue.album["title"] == "A"
    assert ctrl._queue.album["artist"] == "Artist A"
    assert win.current_artist_label.text() == "Artist A"


def test_next_skips_unavailable_tracks(harness):
    ctrl, _engine, player, _win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": ""},
            {"title": "3", "duration": 1000, "url": "u3"},
        ],
    }, "")
    ctrl._play_track(0)

    ctrl._on_next_clicked()

    assert ctrl._queue.index == 2
    assert player.url == "u3"


def test_next_keeps_current_when_no_track_is_playable(harness):
    ctrl, _engine, player, win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": ""},
        ],
    }, "")
    ctrl._play_track(0)

    ctrl._on_next_clicked()

    assert ctrl._queue.index == 0
    assert player.url == "u1"
    assert "No playable" in win.statusBar().currentMessage()


def test_previous_skips_unavailable_tracks(harness):
    ctrl, _engine, player, _win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": ""},
            {"title": "3", "duration": 1000, "url": "u3"},
        ],
    }, "")
    ctrl._play_track(2)

    ctrl._on_prev_clicked()

    assert ctrl._queue.index == 0
    assert player.url == "u1"


def test_track_ended_skips_unavailable_tracks(harness):
    ctrl, _engine, player, _win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": ""},
            {"title": "3", "duration": 1000, "url": "u3"},
        ],
    }, "")
    ctrl._play_track(0)

    ctrl._on_track_ended()

    assert ctrl._queue.index == 2
    assert player.url == "u3"


def test_track_ended_sets_terminal_state(harness):
    from bandcamp_player.ui.icons import SVG_PLAY

    ctrl, _engine, _player, win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": ""},
        ],
    }, "")
    ctrl._play_track(0)

    ctrl._on_track_ended()

    assert ctrl._queue.index == -1
    assert ctrl._playing is False
    assert win.play_pause_button._svg == SVG_PLAY


def test_track_ended_advances(harness):
    ctrl, _engine, _player, _win = harness
    ctrl._on_album_data(True, {
        "title": "A",
        "art_id": 1,
        "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": "u2"},
        ],
    }, "")
    ctrl._play_track(0)
    ctrl._on_track_ended()
    assert ctrl._queue.index == 1


def test_search_error_view_offers_retry(harness):
    from PySide6.QtWidgets import QLabel, QPushButton

    ctrl, engine, _player, win = harness
    ctrl._on_search_requested("chamber")
    ctrl._on_search_results(False, [], "HTTP 503 Service Unavailable")
    panel = win.search_view.content_layout.itemAt(0).widget()
    label = panel.findChild(QLabel, "errorLabel")
    assert "HTTP 503" in label.text()
    button = panel.findChild(QPushButton, "retryButton")
    button.click()
    assert engine.searches == ["chamber", "chamber"]
    assert win.stacked_widget.currentWidget() is win.search_results_widget


def test_album_error_view_offers_retry(harness):
    from PySide6.QtWidgets import QLabel, QPushButton

    ctrl, engine, _player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(False, {}, "Album failed", engine.album_navigation_ids[-1])
    panel = win.tracklist_layout.itemAt(0).widget()
    label = panel.findChild(QLabel, "errorLabel")
    assert "Album failed" in label.text()
    panel.findChild(QPushButton, "retryButton").click()
    assert engine.album_calls == [(1, 2, "a"), (1, 2, "a")]
    assert win.stacked_widget.currentWidget() is win.tracklist_widget
    assert "Loading tracklist" in win.tracklist_layout.itemAt(0).widget().text()


def test_artist_error_view_offers_retry(harness):
    from PySide6.QtWidgets import QLabel, QPushButton

    ctrl, engine, _player, win = harness
    ctrl._on_artist_clicked(7)
    ctrl._on_artist_data(False, {}, "Artist failed", engine.artist_navigation_ids[-1])
    panel = win.discography_layout.itemAt(0).widget()
    label = panel.findChild(QLabel, "errorLabel")
    assert "Artist failed" in label.text()
    panel.findChild(QPushButton, "retryButton").click()
    assert engine.artist_calls == [7, 7]
    assert win.stacked_widget.currentWidget() is win.artist_discography_widget


def test_empty_search_shows_no_results_placeholder(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_search_requested("zzzz")
    assert win.search_view.content_layout.count() == 1
    ctrl._on_search_results(True, [], "")
    label = win.search_view.content_layout.itemAt(0).widget()
    assert 'No results for "zzzz"' in label.text()


def test_empty_album_shows_tracklist_placeholder(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_album_data(True, {"title": "A", "tracks": []}, "")
    assert win.tracklist_layout.count() == 1
    assert "No tracks" in win.tracklist_layout.itemAt(0).widget().text()


def test_empty_artist_shows_discography_placeholder(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_artist_data(True, {"name": "A", "albums": []}, "")
    assert win.discography_layout.count() == 1
    assert "No releases" in win.discography_layout.itemAt(0).widget().text()


def test_non_streamable_track_is_disabled(harness):
    ctrl, _engine, player, win = harness
    ctrl._on_album_data(True, {
        "title": "A",
        "tracks": [
            {"title": "Streamable", "duration": 1000, "url": "u1"},
            {"title": "No stream", "duration": 1000, "url": ""},
        ],
    }, "")
    row = win.tracklist_layout.itemAt(1).widget()
    assert row._streamable is False
    ctrl._play_track(1)
    assert player.url is None
    assert ctrl._queue.index == -1
    assert "not available" in win.statusBar().currentMessage()


def test_playback_error_stops_and_shows_status(harness):
    ctrl, _engine, _player, win = harness
    ctrl._on_playback_error()
    assert "Playback error" in win.statusBar().currentMessage()


def test_search_signal_wiring(harness, qtbot):
    ctrl, engine, _player, win = harness
    ctrl._on_search_requested("Chamber")
    engine.search_results_ready.emit(True, [
        {"type": "album", "title": "Tears of Joy", "artist": "Chamber",
         "band_id": 1, "id": 2, "image_url": "", "url": ""},
    ], "", ctrl._navigation_id)
    qtbot.wait(100)
    assert win.results_layout.count() == 1  # one section widget


def test_album_card_click_connects_signal(harness, qtbot):
    ctrl, engine, _player, win = harness
    ctrl._on_artist_clicked(4199458029)
    ctrl._on_artist_data(True, {
        "name": "Chamber",
        "image_url": "",
        "albums": [{"title": "Tears of Joy", "item_id": 609345249, "item_type": "album", "image_url": ""}],
    }, "")
    card = win.discography_layout.itemAt(0).widget()
    card.clicked.emit(4199458029, 609345249, "album")
    assert engine.album_calls == [(4199458029, 609345249, "album")]


def test_track_search_result_fetches_tralbum(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_search_results(True, [
        {"type": "track", "title": "Chamber", "artist": "Chamber",
         "band_id": 4199458029, "id": 891815764, "image_url": "", "url": ""},
    ], "")
    assert win.results_layout.count() == 1  # one 'Tracks' section
    card = win.search_view.sections["track"]["grid"].itemAt(0).widget()
    card.clicked.emit(4199458029, 891815764, "track")
    assert engine.album_calls == [(4199458029, 891815764, "t")]


class FakeMpris(QObject):
    command_requested = Signal(str, int)
    set_position_requested = Signal(str, 'qint64')
    volume_requested = Signal(float)

    def __init__(self):
        super().__init__()
        self.track_args = None
        self.track_id = ""
        self.track_seq = 0
        self.playback_status = None
        self.position_ms = None
        self.seeked_ms = None
        self.volume = 1.0

    def set_track(self, title, artist="", album="", duration_ms=0, art_url=""):
        self.track_args = (title, artist, album, duration_ms, art_url)
        self.track_seq += 1
        self.track_id = f"/org/mpris/MediaPlayer2/Track/{self.track_seq}"

    def is_current_track(self, track_id):
        return bool(self.track_id) and track_id == self.track_id

    def set_playback(self, status, metadata=None):
        self.playback_status = status

    def set_position_ms(self, ms):
        self.position_ms = ms

    def set_volume(self, volume):
        self.volume = volume

    def emit_seeked(self, ms):
        self.seeked_ms = ms

    def set_navigation(self, can_next, can_previous):
        self.nav = (can_next, can_previous)


@pytest.fixture
def mpris_harness(window, qtbot):
    from bandcamp_player.core.controller import Controller

    engine = FakeEngine()
    player = FakePlayer()
    mpris = FakeMpris()
    controller = Controller(window, engine=engine, player=player, mpris=mpris)
    return controller, engine, player, window, mpris


def _load_two_track_album(ctrl):
    ctrl._on_album_data(True, {
        "title": "A Love To Kill For",
        "artist": "Chamber",
        "art_id": 1,
        "tracks": [
            {"title": "Chamber", "duration": 70000, "url": "https://stream/1"},
            {"title": "Retribution", "duration": 137000, "url": "https://stream/2"},
        ],
    }, "")


def test_mpris_initial_volume_matches_ui(mpris_harness):
    _ctrl, _engine, _player, win, mpris = mpris_harness
    assert mpris.volume == win.get_volume() / 100


def test_mpris_volume_uses_float_signal(mpris_harness):
    ctrl, _engine, player, win, mpris = mpris_harness
    ctrl._on_mpris_volume(0.35)
    assert player.volume == 35
    assert win.get_volume() == 35
    assert mpris.volume == 0.35
    ctrl._on_mpris_volume(1.0)
    assert player.volume == 100


def test_ui_volume_updates_mpris(mpris_harness):
    _ctrl, _engine, _player, win, mpris = mpris_harness
    win.volume_slider.setValue(42)
    assert mpris.volume == 0.42


def test_mpris_pause_after_last_track_restarts_album(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(1)
    ctrl._on_track_ended()
    assert ctrl._queue.index == -1
    ctrl._on_mpris_command("play", 0)
    assert ctrl._queue.index == 0
    assert player.url == "https://stream/1"
    assert mpris.playback_status == "Playing"


def test_mpris_quit_calls_window_quit(window, qtbot, monkeypatch):
    from bandcamp_player.core.controller import Controller

    engine = FakeEngine()
    player = FakePlayer()
    mpris = FakeMpris()
    controller = Controller(window, engine=engine, player=player, mpris=mpris)
    quitted = []
    monkeypatch.setattr(window, "quit", lambda: quitted.append(True))
    controller._on_mpris_command("quit", 0)
    assert quitted == [True]


def test_artist_name_sent_to_mpris(mpris_harness):
    ctrl, _engine, _player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    assert mpris.track_args[1] == "Chamber"


def test_mpris_keeps_playing_album_metadata_after_browsing(mpris_harness):
    ctrl, _engine, _player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    ctrl._on_album_data(True, {
        "title": "Other Album",
        "artist": "Other Artist",
        "art_id": 2,
        "tracks": [{"title": "Other", "duration": 1000, "url": "other"}],
    }, "")

    ctrl._on_track_ended()

    assert mpris.track_args[0] == "Retribution"
    assert mpris.track_args[1] == "Chamber"
    assert mpris.track_args[2] == "A Love To Kill For"
    assert mpris.track_args[4].endswith("a1_16.jpg")


def test_pause_command_does_not_resume(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    player._playing = False
    ctrl._on_mpris_command("pause", 0)
    assert player.is_playing() is False
    assert mpris.playback_status == "Paused"


def test_mpris_set_position_seeks_player(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    mpris.set_position_requested.emit(mpris.track_id, 5000000)
    assert player._time == 5000
    assert mpris.seeked_ms == 5000


def test_mpris_set_position_ignores_old_track(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    player._time = 1000
    mpris.set_position_requested.emit("/org/mpris/MediaPlayer2/Track/999", 5000000)
    assert player._time == 1000


def test_mpris_position_is_clamped(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    player._length = 70000
    mpris.set_position_requested.emit(mpris.track_id, 999000000)
    assert player._time == 70000
    mpris.set_position_requested.emit(mpris.track_id, -5000000)
    assert player._time == 0


def test_mpris_stop_publishes_stopped(mpris_harness):
    ctrl, _engine, _player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._play_track(0)
    ctrl._on_mpris_command("stop", 0)
    assert mpris.playback_status == "Stopped"
    assert mpris.position_ms == 0


def test_mpris_seek_emits_seeked(mpris_harness):
    ctrl, _engine, player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    player._time = 1000
    ctrl._on_mpris_command("seek", 2000000)
    assert player._time == 3000
    assert mpris.seeked_ms == 3000


def test_ui_seek_emits_seeked(mpris_harness):
    ctrl, _engine, _player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._on_progress_moved(15000)
    assert mpris.seeked_ms == 15000


def test_position_tick_does_not_emit_seeked(mpris_harness):
    ctrl, _engine, _player, _win, mpris = mpris_harness
    _load_two_track_album(ctrl)
    ctrl._on_position_changed(12000)
    assert mpris.position_ms == 12000
    assert mpris.seeked_ms is None


def test_playback_error_refreshes_stale_url(harness):
    ctrl, engine, player, _win = harness
    ctrl._on_album_clicked(4199458029, 609345249, "a")
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"},
            {"track_id": 22, "title": "2", "duration": 1000, "url": "old/2"},
        ],
    }, "", engine.album_navigation_ids[-1])
    ctrl._play_track(0)
    assert player.url == "old/1"
    ctrl._on_playback_error()
    assert engine.refresh_calls == [(4199458029, 609345249, "a")]
    request_id = engine.refresh_request_ids[-1]
    ctrl._on_album_refresh(True, {
        "title": "A", "tracks": [
            {"track_id": 22, "title": "2", "duration": 1000, "url": "fresh/2"},
            {"track_id": 11, "title": "1", "duration": 1000, "url": "fresh/1"},
        ],
    }, "", request_id)
    assert player.url == "fresh/1"
    assert ctrl._queue.tracks[1]["url"] == "fresh/2"
    assert ctrl._pending_queue_refresh_id is None


def test_queue_refresh_matches_tracks_by_identity(harness):
    ctrl, _engine, _player, _win = harness
    ctrl._queue.load([
        {"track_id": 10, "title": "one", "url": "old/1"},
        {"track_id": 20, "title": "two", "url": "old/2"},
        {"track_id": 30, "title": "three", "url": "old/3"},
        {"track_id": 40, "title": "four", "url": "old/4"},
    ], 0)
    ctrl._queue_album_key = (1, 2, "a")

    ctrl._refresh_queue_urls({
        "tracks": [
            {"track_id": 30, "title": "three", "url": "fresh/3"},
            {"track_id": 10, "title": "one", "url": "fresh/1"},
            {"track_id": 20, "title": "two", "url": ""},
        ],
    })

    assert [track["url"] for track in ctrl._queue.tracks] == [
        "fresh/1",
        "",
        "fresh/3",
        "",
    ]


def test_failed_queue_refresh_allows_album_navigation(harness):
    ctrl, engine, _player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(True, {
        "title": "Playing album",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"}],
    }, "", engine.album_navigation_ids[-1])
    ctrl._play_track(0)
    ctrl._on_playback_error()
    request_id = engine.refresh_request_ids[-1]

    ctrl._on_album_refresh(False, {}, "Network error", request_id)
    assert ctrl._pending_queue_refresh_id is None
    assert "Network error" in win.statusBar().currentMessage()

    ctrl._on_album_clicked(3, 4, "a")
    ctrl._on_album_data(True, {
        "title": "Selected album",
        "tracks": [],
    }, "", engine.album_navigation_ids[-1])

    assert win.album_title_label.text() == "Selected album"
    assert win.stacked_widget.currentWidget() is win.tracklist_widget


def test_queue_refresh_does_not_replace_new_album_view(harness):
    ctrl, engine, player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(True, {
        "title": "Playing album",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"}],
    }, "", engine.album_navigation_ids[-1])
    ctrl._play_track(0)
    ctrl._on_playback_error()
    request_id = engine.refresh_request_ids[-1]

    ctrl._on_album_clicked(3, 4, "a")
    ctrl._on_album_data(True, {
        "title": "Selected album",
        "tracks": [{"track_id": 33, "title": "x", "duration": 1000, "url": "selected/x"}],
    }, "", engine.album_navigation_ids[-1])
    ctrl._on_album_refresh(True, {
        "title": "Playing album",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "fresh/1"}],
    }, "", request_id)

    assert win.album_title_label.text() == "Selected album"
    assert ctrl._view_tracks[0]["url"] == "selected/x"
    assert ctrl._queue.current()["url"] == "fresh/1"
    assert player.url == "fresh/1"


def test_track_selection_drops_old_queue_refresh(harness):
    ctrl, engine, player, _win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"},
            {"track_id": 22, "title": "2", "duration": 1000, "url": "old/2"},
        ],
    }, "", engine.album_navigation_ids[-1])
    ctrl._play_track(0)
    ctrl._on_playback_error()
    request_id = engine.refresh_request_ids[-1]

    ctrl._play_track(1)
    assert player.url == "old/2"
    ctrl._on_album_refresh(True, {
        "title": "A", "tracks": [
            {"track_id": 22, "title": "2", "duration": 1000, "url": "fresh/2"},
            {"track_id": 11, "title": "1", "duration": 1000, "url": "fresh/1"},
        ],
    }, "", request_id)

    assert player.url == "old/2"
    assert ctrl._pending_queue_refresh_id is None


def test_repeated_playback_errors_allow_one_refresh(harness):
    ctrl, engine, player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(True, {
        "title": "A",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"}],
    }, "", engine.album_navigation_ids[-1])
    ctrl._play_track(0)

    ctrl._on_playback_error()
    ctrl._on_playback_error()
    assert len(engine.refresh_calls) == 1
    request_id = engine.refresh_request_ids[-1]
    ctrl._on_album_refresh(True, {
        "title": "A",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "fresh/1"}],
    }, "", request_id)
    assert player.url == "fresh/1"

    ctrl._on_playback_error()
    assert len(engine.refresh_calls) == 1
    assert ctrl._pending_queue_refresh_id is None
    assert "Playback error" in win.statusBar().currentMessage()


def test_rejected_playback_starts_queue_refresh(harness):
    ctrl, engine, player, win = harness
    ctrl._on_album_clicked(1, 2, "a")
    ctrl._on_album_data(True, {
        "title": "A",
        "tracks": [{"track_id": 11, "title": "1", "duration": 1000, "url": "old/1"}],
    }, "", engine.album_navigation_ids[-1])
    player.load_result = False

    ctrl._play_track(0)

    assert ctrl._playing is False
    assert engine.refresh_calls == [(1, 2, "a")]
    assert win.current_track_label.text() == "No track playing"


def test_prev_restarts_when_past_three_seconds(harness):
    ctrl, _engine, player, _win = harness
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 100000, "url": "u1"},
            {"title": "2", "duration": 100000, "url": "u2"},
        ],
    }, "")
    ctrl._play_track(0)
    player._time = 5000
    ctrl._on_prev_clicked()
    assert player._time == 0
    assert ctrl._queue.index == 0


def test_navigation_updates_mpris(harness):
    ctrl, _engine, _player, _win = harness
    ctrl.mpris = FakeMpris()
    ctrl._on_album_data(True, {
        "title": "A", "tracks": [
            {"title": "1", "duration": 1000, "url": "u1"},
            {"title": "2", "duration": 1000, "url": "u2"},
        ],
    }, "")
    ctrl._play_track(0)
    assert ctrl.mpris.nav == (True, False)
    ctrl._play_track(1)
    assert ctrl.mpris.nav == (False, True)


# --- session restore ------------------------------------------------------

@pytest.fixture
def session_settings(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    import bandcamp_player.core.controller as controller_module

    settings = QSettings(str(tmp_path / "session.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(controller_module, "QSettings", lambda: settings)
    return settings


def _two_track_album():
    return {
        "title": "A", "artist": "Chamber", "art_id": 1,
        "tracks": [
            {"title": "1", "duration": 10000, "url": "u1"},
            {"title": "2", "duration": 10000, "url": "u2"},
        ],
    }


def test_save_session_writes_queue_state(harness, session_settings):
    ctrl, _engine, player, _win = harness
    ctrl._on_album_clicked(4199458029, 609345249, "a")
    ctrl._on_album_data(True, _two_track_album(), "")
    ctrl._play_track(1)
    player._time = 5000

    ctrl._save_session()

    assert int(session_settings.value("session/band_id")) == 4199458029
    assert int(session_settings.value("session/tralbum_id")) == 609345249
    assert session_settings.value("session/tralbum_type") == "a"
    assert int(session_settings.value("session/queue_index")) == 1
    assert int(session_settings.value("session/position_ms")) == 5000


def test_restore_session_reopens_album_and_position(harness, session_settings):
    ctrl, engine, player, win = harness
    session_settings.setValue("session/band_id", 4199458029)
    session_settings.setValue("session/tralbum_id", 609345249)
    session_settings.setValue("session/tralbum_type", "a")
    session_settings.setValue("session/queue_index", 1)
    session_settings.setValue("session/position_ms", 5000)

    ctrl.restore_session()
    assert engine.album_calls == [(4199458029, 609345249, "a")]
    assert ctrl._restoring_session is True

    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)

    assert ctrl._restoring_session is False
    assert ctrl._queue.index == 1
    assert ctrl._resume_position_ms == 5000
    assert win.tracklist_layout.count() == 2
    assert player.url is None

    ctrl._on_play_pause_clicked()
    assert player.url == "u2"
    assert player.start_ms == 5000


def test_restore_session_without_saved_state_does_nothing(harness, session_settings):
    ctrl, engine, _player, _win = harness

    ctrl.restore_session()

    assert engine.album_calls == []
    assert ctrl._restoring_session is False


def test_restore_session_clamps_bad_values(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    session_settings.setValue("session/band_id", 1)
    session_settings.setValue("session/tralbum_id", 2)
    session_settings.setValue("session/queue_index", 99)
    session_settings.setValue("session/position_ms", 999999)

    ctrl.restore_session()
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)

    assert ctrl._queue.index == 1
    assert ctrl._resume_position_ms == 0


def test_save_session_without_album_clears_saved_state(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    session_settings.setValue("session/band_id", 1)

    ctrl._save_session()

    assert session_settings.value("session/band_id") is None


def test_restore_failure_clears_saved_state(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    session_settings.setValue("session/band_id", 1)
    session_settings.setValue("session/tralbum_id", 2)

    ctrl.restore_session()
    ctrl._on_album_data(False, {}, "HTTP 500", ctrl._navigation_id)

    assert ctrl._restoring_session is False
    assert ctrl._resume_position_ms is None
    assert session_settings.value("session/band_id") is None


def test_new_navigation_cancels_pending_restore(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    session_settings.setValue("session/band_id", 1)
    session_settings.setValue("session/tralbum_id", 2)

    ctrl.restore_session()
    ctrl._on_album_clicked(3, 4, "a")

    assert ctrl._restoring_session is False


# --- back navigation after restore ----------------------------------------

def test_save_session_saves_navigation_context(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    ctrl._on_search_requested("chamber")
    ctrl._on_artist_clicked(4199458029)
    ctrl._on_artist_data(
        True,
        {"name": "Chamber", "image_url": "", "albums": []},
        "",
        ctrl._navigation_id,
    )
    ctrl._on_album_clicked(4199458029, 609345249, "a")
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)

    ctrl._save_session()

    assert session_settings.value("session/nav_stack") == "search|artist|album"
    assert session_settings.value("session/search_query") == "chamber"


def test_restore_session_restores_navigation_context(harness, session_settings):
    ctrl, _engine, _player, _win = harness
    session_settings.setValue("session/band_id", 4199458029)
    session_settings.setValue("session/tralbum_id", 609345249)
    session_settings.setValue("session/nav_stack", "search,artist,album")
    session_settings.setValue("session/search_query", "chamber")

    ctrl.restore_session()
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)

    assert ctrl._nav_stack == ["search", "artist", "album"]


def test_back_from_restored_album_fetches_artist(harness, session_settings):
    ctrl, engine, _player, _win = harness
    session_settings.setValue("session/band_id", 4199458029)
    session_settings.setValue("session/tralbum_id", 609345249)
    session_settings.setValue("session/nav_stack", "search,artist,album")

    ctrl.restore_session()
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)
    ctrl._on_back()

    assert engine.artist_calls == [4199458029]
    assert ctrl._nav_stack == ["search", "artist"]


def test_back_from_restored_album_reruns_search(harness, session_settings):
    ctrl, engine, _player, _win = harness
    session_settings.setValue("session/band_id", 4199458029)
    session_settings.setValue("session/tralbum_id", 609345249)
    session_settings.setValue("session/nav_stack", "search,album")
    session_settings.setValue("session/search_query", "chamber")

    ctrl.restore_session()
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)
    ctrl._on_back()

    assert engine.searches == ["chamber"]
    assert ctrl._nav_stack == ["search"]


def test_back_without_query_shows_placeholder(harness, session_settings):
    ctrl, _engine, _player, win = harness
    session_settings.setValue("session/band_id", 4199458029)
    session_settings.setValue("session/tralbum_id", 609345249)
    session_settings.setValue("session/nav_stack", "search,album")

    ctrl.restore_session()
    ctrl._on_album_data(True, _two_track_album(), "", ctrl._navigation_id)
    ctrl._on_back()

    label = win.search_view.content_layout.itemAt(0).widget()
    assert "Search for artists" in label.text()
