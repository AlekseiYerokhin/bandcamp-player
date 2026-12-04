import pytest

pytest.importorskip("PySide6.QtCore")
pytest.importorskip("vlc")


class FakeMedia:
    def __init__(self, url):
        self.url = url
        self.options = []

    def add_option(self, option):
        self.options.append(option)


class FakeEventManager:
    def __init__(self):
        self.callbacks = {}

    def event_attach(self, event_type, callback):
        self.callbacks[event_type] = callback

    def trigger(self, event_type, payload=None):
        self.callbacks[event_type](payload)


class FakeVlcPlayer:
    def __init__(self):
        self.events = FakeEventManager()
        self.media = None
        self.play_result = 0
        self.paused = None
        self.stopped = False
        self.time = 0
        self.length = 0
        self.volume = None
        self.position = None

    def event_manager(self):
        return self.events

    def set_media(self, media):
        self.media = media

    def play(self):
        return self.play_result

    def set_pause(self, paused):
        self.paused = paused

    def stop(self):
        self.stopped = True

    def audio_set_volume(self, volume):
        self.volume = volume

    def set_position(self, position):
        self.position = position

    def is_playing(self):
        return False

    def get_length(self):
        return self.length

    def get_time(self):
        return self.time


class FakeInstance:
    def __init__(self):
        self.player = FakeVlcPlayer()
        self.media = []

    def media_new(self, url):
        media = FakeMedia(url)
        self.media.append(media)
        return media

    def media_player_new(self):
        return self.player


@pytest.fixture
def audio_player(qtbot, monkeypatch):
    import vlc

    import bandcamp_player.core.player as player_module

    instance = FakeInstance()
    monkeypatch.setattr(player_module.vlc, "Instance", lambda *args: instance)
    player = player_module.AudioPlayer()
    return player, instance, vlc.EventType


def test_playing_event_starts_timer_and_reports_state(audio_player):
    player, instance, event_type = audio_player
    states = []
    player.playback_state_changed.connect(states.append)

    assert player.load_and_play("https://stream/1") is True
    assert instance.media[0].options == [
        ":http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    ]
    assert states == []
    assert player._position_timer.isActive() is False

    instance.player.events.trigger(event_type.MediaPlayerPlaying)

    assert states == [1]
    assert player._position_timer.isActive() is True


def test_rejected_play_returns_false_without_state(audio_player):
    player, instance, _event_type = audio_player
    states = []
    player.playback_state_changed.connect(states.append)
    instance.player.play_result = -1

    assert player.load_and_play("https://stream/1") is False
    assert player.play() is False
    assert states == []
    assert player._position_timer.isActive() is False


def test_terminal_events_stop_timer(audio_player):
    player, instance, event_type = audio_player
    states = []
    ended = []
    errors = []
    player.playback_state_changed.connect(states.append)
    player.track_ended.connect(lambda: ended.append(True))
    player.playback_error.connect(lambda: errors.append(True))
    player.load_and_play("https://stream/1")
    instance.player.events.trigger(event_type.MediaPlayerPlaying)

    instance.player.events.trigger(event_type.MediaPlayerEndReached)
    assert ended == [True]
    assert states[-1] == 0
    assert player._position_timer.isActive() is False

    instance.player.events.trigger(event_type.MediaPlayerPlaying)
    instance.player.events.trigger(event_type.MediaPlayerEncounteredError)
    assert errors == [True]
    assert states[-1] == 0
    assert player._position_timer.isActive() is False


def test_pause_waits_for_event_and_stop_reports_state(audio_player):
    player, instance, event_type = audio_player
    states = []
    player.playback_state_changed.connect(states.append)
    player.load_and_play("https://stream/1")
    instance.player.events.trigger(event_type.MediaPlayerPlaying)

    player.pause()
    assert instance.player.paused == 1
    assert states == [1]
    assert player._position_timer.isActive() is False
    instance.player.events.trigger(event_type.MediaPlayerPaused)
    assert states == [1, 0]

    instance.player.events.trigger(event_type.MediaPlayerPlaying)
    player.stop()
    assert instance.player.stopped is True
    assert states == [1, 0, 1, 0]
    instance.player.events.trigger(event_type.MediaPlayerStopped)
    assert states == [1, 0, 1, 0]


def test_negative_position_is_ignored(audio_player):
    player, instance, _event_type = audio_player
    positions = []
    player.position_changed.connect(positions.append)
    instance.player.time = -1

    player._update_position()
    assert positions == []

    instance.player.time = 1200
    player._update_position()
    assert positions == [1200]


def test_pending_seek_waits_for_length(audio_player):
    player, instance, _event_type = audio_player
    instance.player.length = 0

    player.load_and_play("https://stream/1", start_ms=3000)
    player._update_position()

    assert instance.player.position is None
    assert player._pending_seek_ms == 3000


def test_pending_seek_applies_once(audio_player):
    player, instance, _event_type = audio_player
    instance.player.length = 10000

    player.load_and_play("https://stream/1", start_ms=3000)
    player._update_position()
    assert instance.player.position == 0.3
    assert player._pending_seek_ms is None

    instance.player.position = None
    player._update_position()
    assert instance.player.position is None


def test_pending_seek_is_clamped_near_the_end(audio_player):
    player, instance, _event_type = audio_player
    instance.player.length = 10000

    player.load_and_play("https://stream/1", start_ms=99999)
    player._update_position()

    assert instance.player.position == 0.9
    assert player._pending_seek_ms is None


def test_no_pending_seek_does_not_seek(audio_player):
    player, instance, _event_type = audio_player
    instance.player.length = 10000

    player.load_and_play("https://stream/1")
    player._update_position()

    assert instance.player.position is None
