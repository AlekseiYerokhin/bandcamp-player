"""UI view tests — adaptive grid reflow and view construction (offscreen)."""

import pytest

pytest.importorskip("PySide6.QtWidgets")


@pytest.fixture
def grid(qtbot):
    from bandcamp_player.ui.views import GridContainer

    container = GridContainer()
    qtbot.addWidget(container)
    return container


def test_card_grid_columns_follow_width(grid):
    for _i in range(6):
        grid.grid.add_card(_fake_card())
    assert grid.grid.columns_for_width(700) == 3
    assert grid.grid.columns_for_width(1200) == 5
    assert grid.grid.columns_for_width(1900) == 8


@pytest.mark.parametrize("width", [480, 700, 1000, 1200, 1900])
def test_card_grid_insertions_use_unique_cells(qtbot, width):
    from bandcamp_player.ui.views import GridContainer

    grid = GridContainer()
    qtbot.addWidget(grid)
    grid.resize(width, 600)
    for _i in range(8):
        grid.grid.add_card(_fake_card())

    columns = grid.grid.columns_for_width(width)
    positions = [grid.grid.getItemPosition(index)[:2] for index in range(grid.grid.count())]
    expected = [(index // columns, index % columns) for index in range(8)]
    assert positions == expected


def test_card_grid_reflow_keeps_cards(grid):
    from bandcamp_player.ui.cards import AlbumCard

    for i in range(6):
        grid.grid.add_card(AlbumCard(f"Album {i}"))
    grid.grid.reflow(1200)
    assert grid.grid._last_columns == 5
    assert grid.grid.count_cards() == 6
    positions = [grid.grid.getItemPosition(index)[:2] for index in range(6)]
    assert len(set(positions)) == 6
    grid.grid.reflow(700)
    assert grid.grid._last_columns == 3
    assert grid.grid.count_cards() == 6
    positions = [grid.grid.getItemPosition(index)[:2] for index in range(6)]
    assert len(set(positions)) == 6


def test_abort_image_group_keeps_unrelated_requests(qtbot, monkeypatch):
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QPixmapCache
    from PySide6.QtWidgets import QLabel

    from bandcamp_player.ui.image_loader import ImageLoader

    class FakeReply(QObject):
        def __init__(self):
            super().__init__()
            self.aborted = False

        def abort(self):
            self.aborted = True

    QPixmapCache.clear()
    loader = ImageLoader()
    replies = [FakeReply(), FakeReply()]
    labels = [QLabel(), QLabel()]
    qtbot.addWidget(labels[0])
    qtbot.addWidget(labels[1])
    pending_replies = iter(replies)
    monkeypatch.setattr(loader._manager, "get", lambda request: next(pending_replies))

    loader.load("https://example.invalid/search.jpg", labels[0], group="search")
    loader.load("https://example.invalid/album.jpg", labels[1], group="album_header")

    loader.abort_group("album_header")

    assert replies[0].aborted is False
    assert replies[1].aborted is True
    assert len(loader._pending) == 1


def test_artwork_headers_clear_before_empty_and_new_loads(qtbot):
    from PySide6.QtGui import QPixmap

    from bandcamp_player.ui.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    loaded = []
    window._image_loader.load = lambda url, label, size, group=None: loaded.append(
        (url, label, size, group)
    )
    old_pixmap = QPixmap(10, 10)
    window.album_cover_label.setPixmap(old_pixmap)
    window.artist_image_label.setPixmap(old_pixmap)

    window.set_album_cover("")
    window.set_artist_image("")

    assert window.album_cover_label.pixmap().isNull()
    assert window.artist_image_label.pixmap().isNull()
    assert loaded == []

    window.set_album_cover("https://example.invalid/album.jpg")
    window.set_artist_image("https://example.invalid/artist.jpg")

    assert window.album_cover_label.pixmap().isNull()
    assert window.artist_image_label.pixmap().isNull()
    assert loaded[0][0].endswith("album.jpg")
    assert loaded[0][3] == "album_header"
    assert loaded[1][0].endswith("artist.jpg")
    assert loaded[1][3] == "artist_header"


def test_views_build_and_clear(qtbot):
    from PySide6.QtWidgets import QWidget

    from bandcamp_player.ui.image_loader import ImageLoader
    from bandcamp_player.ui.views import ArtistDiscographyView, SearchResultsView, TracklistView

    parent = QWidget()
    qtbot.addWidget(parent)
    loader = ImageLoader(parent)

    search = SearchResultsView(loader, parent)
    search.add_section("album")
    search.add_album("Tears of Joy", "Chamber", None, "album")
    assert search.content_layout.count() == 1
    search.clear()
    assert search.sections == {}

    artist = ArtistDiscographyView(loader, parent)
    artist.add_album("Tears of Joy", None, "album")
    assert artist.content_layout.count_cards() == 1
    artist.clear()
    assert artist.content_layout.count_cards() == 0

    track = TracklistView(loader, parent)
    track.add_track(1, "Chamber", "1:10")
    assert len(track._track_items) == 1
    track.clear()
    assert track._track_items == []


def test_placeholder_appears_in_views(qtbot):
    from bandcamp_player.ui.image_loader import ImageLoader
    from bandcamp_player.ui.views import SearchResultsView

    view = SearchResultsView(ImageLoader(), parent=None)
    qtbot.addWidget(view)
    view.show_placeholder("No results for x")
    assert view.content_layout.count() == 1
    assert "No results" in view.content_layout.itemAt(0).widget().text()


def test_track_row_disabled_when_not_streamable(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from bandcamp_player.ui.cards import TrackRow

    row = TrackRow(0, "No stream", "1:00", streamable=False)
    qtbot.addWidget(row)
    row.show()
    assert row._streamable is False
    got = []
    row.clicked.connect(got.append)
    QTest.mouseClick(row, Qt.MouseButton.LeftButton)
    assert got == []

    row2 = TrackRow(1, "Ok", "1:00")
    qtbot.addWidget(row2)
    row2.show()
    got2 = []
    row2.clicked.connect(got2.append)
    QTest.mouseClick(row2, Qt.MouseButton.LeftButton)
    assert got2 == [1]


def test_track_row_keyboard_activation(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from bandcamp_player.ui.cards import TrackRow

    row = TrackRow(2, "Ok", "1:00")
    qtbot.addWidget(row)
    row.show()
    row.setFocus()
    got = []
    row.clicked.connect(got.append)
    QTest.keyClick(row, Qt.Key.Key_Return)
    assert got == [2]

    row_disabled = TrackRow(3, "No", "1:00", streamable=False)
    qtbot.addWidget(row_disabled)
    row_disabled.show()
    got2 = []
    row_disabled.clicked.connect(got2.append)
    QTest.keyClick(row_disabled, Qt.Key.Key_Return)
    assert got2 == []


def test_album_card_activates_via_keyboard(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest

    from bandcamp_player.ui.cards import AlbumCard

    card = AlbumCard("Tears of Joy")
    card.set_click_data(3, 4, "album")
    qtbot.addWidget(card)
    card.show()
    got = []
    card.clicked.connect(lambda b, i, t: got.append((b, i, t)))
    card.setFocus()
    QTest.keyClick(card, Qt.Key.Key_Return)
    assert got == [(3, 4, "album")]


def test_playback_controls_have_accessible_names(qtbot):
    from bandcamp_player.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    controls = [
        win.search_input,
        win.search_button,
        win.prev_button,
        win.play_pause_button,
        win.next_button,
        win.progress_slider,
        win.volume_button,
        win.volume_slider,
    ]

    assert all(widget.accessibleName() for widget in controls)
    assert all(widget.toolTip() for widget in controls)
    assert win.play_pause_button.accessibleName() == "Play"

    win.set_play_state(True)
    assert win.play_pause_button.accessibleName() == "Pause"
    win.set_play_state(False)
    assert win.play_pause_button.accessibleName() == "Play"

    win.volume_slider.setValue(70)
    win._toggle_mute()
    assert win.volume_button.accessibleName() == "Unmute"
    win._toggle_mute()
    assert win.volume_button.accessibleName() == "Mute"


def test_track_row_accessible_name_tracks_state(qtbot):
    from bandcamp_player.ui.cards import TrackRow

    row = TrackRow(0, "Chamber", "1:10")
    qtbot.addWidget(row)
    assert "Track 1" in row.accessibleName()
    assert "Chamber" in row.accessibleName()

    row.set_active(True)
    assert "playing" in row.accessibleName()

    row.set_streamable(False)
    assert "unavailable" in row.accessibleName()


def test_volume_button_mutes_and_restores(qtbot):
    from bandcamp_player.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win.volume_slider.setValue(70)
    win._toggle_mute()
    assert win.volume_slider.value() == 0
    assert win._muted is True
    win._toggle_mute()
    assert win.volume_slider.value() == 70
    assert win._muted is False


def test_volume_button_unmutes_from_zero(qtbot):
    from bandcamp_player.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win.volume_slider.setValue(0)
    win._toggle_mute()
    assert win._muted is True
    win._toggle_mute()
    assert win.volume_slider.value() == 70


def test_manual_volume_change_clears_mute(qtbot):
    from bandcamp_player.ui.main_window import MainWindow

    win = MainWindow()
    qtbot.addWidget(win)
    win.volume_slider.setValue(70)
    win._toggle_mute()
    assert win._muted is True

    win.volume_slider.setValue(40)

    assert win._muted is False
    assert win._pre_mute_volume == 40
    assert win.volume_button.accessibleName() == "Mute"
    win._toggle_mute()
    assert win.volume_slider.value() == 0
    win._toggle_mute()
    assert win.volume_slider.value() == 40


def test_track_row_keeps_grey_after_highlight(qtbot):
    from bandcamp_player.ui.cards import TrackRow

    row = TrackRow(0, "No stream", "1:00", streamable=False)
    qtbot.addWidget(row)
    row.set_streamable(False)
    assert row.property("disabled") is True
    row.set_active(False)
    assert row.property("disabled") is True
    assert row._streamable is False


def test_play_pause_click_drives_player(qtbot):
    """Integration: a real click on the play/pause button must reach the player.

    Regression guard for the P2 signal refactor that left the button unwired
    (Space worked via shortcut, clicks did nothing).
    """
    from PySide6.QtCore import QObject, Qt, Signal
    from PySide6.QtTest import QTest

    from bandcamp_player.core.controller import Controller
    from bandcamp_player.ui.main_window import MainWindow

    class FakeEngine(QObject):
        search_results_ready = Signal(bool, list, str, int)
        album_data_ready = Signal(bool, dict, str, int)
        album_refresh_ready = Signal(bool, dict, str, int)
        artist_data_ready = Signal(bool, dict, str, int)

        def search(self, q, navigation_id=None):
            pass

        def get_artist_data(self, b, navigation_id=None):
            pass

        def get_album_data(self, *a, **kwargs):
            pass

        def refresh_album_data(self, *a, **kwargs):
            pass

        def cleanup(self):
            pass

    class FakePlayer(QObject):
        position_changed = Signal(int)
        playback_state_changed = Signal(int)
        track_ended = Signal()
        playback_error = Signal()

        def __init__(self):
            super().__init__()
            self._playing = False
            self._time = 0

        def load_and_play(self, url, start_ms=None):
            self._playing = True
            return True

        def play(self):
            self._playing = True
            return True

        def pause(self):
            self._playing = False

        def stop(self):
            self._playing = False

        def set_position(self, ms):
            self._time = ms

        def is_playing(self):
            return self._playing

        def get_length(self):
            return 0

        def get_time(self):
            return self._time

        def set_volume(self, v):
            pass

        def cleanup(self):
            pass

    win = MainWindow()
    qtbot.addWidget(win)
    player = FakePlayer()
    ctrl = Controller(win, engine=FakeEngine(), player=player)
    win.show()

    ctrl._on_album_data(True, {
        "title": "A",
        "tracks": [{"title": "t1", "duration": 1000, "url": "u1"}],
    }, "")

    QTest.mouseClick(win.play_pause_button, Qt.MouseButton.LeftButton)
    assert player.is_playing() is True
    QTest.mouseClick(win.play_pause_button, Qt.MouseButton.LeftButton)
    assert player.is_playing() is False


def _fake_card():
    from bandcamp_player.ui.cards import AlbumCard

    return AlbumCard("X")
