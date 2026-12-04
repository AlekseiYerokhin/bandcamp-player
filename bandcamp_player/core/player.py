from typing import Any

import vlc
from PySide6.QtCore import QObject, QTimer, Signal


class AudioPlayer(QObject):
    position_changed = Signal(int)
    playback_state_changed = Signal(int)
    track_ended = Signal()
    playback_error = Signal()
    _playing_event = Signal()
    _paused_event = Signal()
    _stopped_event = Signal()
    _end_event = Signal()
    _error_event = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self._instance: Any = vlc.Instance("--no-plugins-cache", "--ignore-config")
        self._player: Any = self._instance.media_player_new()
        self._pending_seek_ms: int | None = None
        self._state = 0

        self._position_timer = QTimer(self)
        self._position_timer.setInterval(500)
        self._position_timer.timeout.connect(self._update_position)
        self._playing_event.connect(self._handle_playing)
        self._paused_event.connect(self._handle_paused)
        self._stopped_event.connect(self._handle_stopped)
        self._end_event.connect(self._handle_end)
        self._error_event.connect(self._handle_error)

        event_manager = self._player.event_manager()
        event_manager.event_attach(vlc.EventType.MediaPlayerPlaying, self._on_playing)
        event_manager.event_attach(vlc.EventType.MediaPlayerPaused, self._on_paused)
        event_manager.event_attach(vlc.EventType.MediaPlayerStopped, self._on_stopped)
        event_manager.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_end_reached)
        event_manager.event_attach(vlc.EventType.MediaPlayerEncounteredError, self._on_error)

    def load_and_play(self, stream_url: str, start_ms: int | None = None) -> bool:
        media = self._instance.media_new(stream_url)
        media.add_option(':http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64)')

        self._pending_seek_ms = start_ms if start_ms and start_ms > 0 else None
        self._player.set_media(media)
        if self._player.play() == -1:
            self._position_timer.stop()
            self._set_state(0)
            return False
        return True

    def play(self) -> bool:
        if self._player.play() == -1:
            self._position_timer.stop()
            self._set_state(0)
            return False
        return True

    def pause(self):
        self._player.set_pause(1)
        self._position_timer.stop()

    def stop(self):
        self._player.stop()
        self._position_timer.stop()
        self._set_state(0)

    def set_volume(self, volume: int):
        self._player.audio_set_volume(volume)

    def set_position(self, position_ms: int):
        duration = self._player.get_length()
        if duration > 0:
            self._player.set_position(position_ms / duration)

    def is_playing(self) -> bool:
        return self._player.is_playing()

    def get_length(self) -> int:
        return self._player.get_length()

    def get_time(self) -> int:
        return self._player.get_time()

    def cleanup(self):
        self.stop()
        self._position_timer.stop()

    def _update_position(self):
        self._apply_pending_seek()
        position = self._player.get_time()
        if position >= 0:
            self.position_changed.emit(position)

    def _apply_pending_seek(self):
        if self._pending_seek_ms is None:
            return
        duration = self._player.get_length()
        if duration <= 0:
            return
        position_ms = min(self._pending_seek_ms, max(0, duration - 1000))
        self._player.set_position(position_ms / duration)
        self._pending_seek_ms = None

    def _set_state(self, state: int):
        if state == self._state:
            return
        self._state = state
        self.playback_state_changed.emit(state)

    def _handle_playing(self):
        self._position_timer.start()
        self._set_state(1)

    def _handle_paused(self):
        self._position_timer.stop()
        self._set_state(0)

    def _handle_stopped(self):
        self._position_timer.stop()
        self._set_state(0)

    def _handle_end(self):
        self._position_timer.stop()
        self._set_state(0)
        self.track_ended.emit()

    def _handle_error(self):
        self._position_timer.stop()
        self._set_state(0)
        self.playback_error.emit()

    def _on_playing(self, event):
        self._playing_event.emit()

    def _on_paused(self, event):
        self._paused_event.emit()

    def _on_stopped(self, event):
        self._stopped_event.emit()

    def _on_end_reached(self, event):
        self._end_event.emit()

    def _on_error(self, event):
        self._error_event.emit()
