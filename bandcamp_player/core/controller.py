from PySide6.QtCore import QObject, QSettings

from .bandcamp_api import BandcampAPI
from .engine import BandcampEngine
from .player import AudioPlayer
from .queue import PlaybackQueue


class Controller(QObject):
    def __init__(self, window, parent=None, engine=None, player=None, mpris=None):
        super().__init__(parent)
        self.window = window
        self.engine = engine or BandcampEngine()
        self.player = player or AudioPlayer()
        self.mpris = mpris
        self._current_band_id: int | None = None
        self._current_tralbum_id: int | None = None
        self._current_tralbum_type = 'a'
        self._current_album_title = ""
        self._current_artist = ""
        self._current_art_url = ""

        self._view_tracks: list[dict] = []
        self._view_album_key: tuple | None = None
        self._queue = PlaybackQueue()
        self._queue_album_key: tuple | None = None
        self._playing = False
        self._restoring_session = False
        self._restore_index = 0
        self._resume_position_ms: int | None = None
        self._restore_nav_stack: list[str] | None = None
        self._album_nav_stack: list[str] | None = None
        self._queue_refresh_id = 0
        self._pending_queue_refresh_id: int | None = None
        self._retried_track_key: tuple | None = None
        self._navigation_id = 0
        self._nav_stack: list[str] = ['search']

        self._search_results = {'album': [], 'track': [], 'artist': []}
        self._last_query = ""

        self._mpris_commands = self._setup_mpris_commands()

        self._connect_signals()
        self._setup_player()

    def _connect_signals(self):
        self.window.closing.connect(self._on_window_closing)
        self.window.search_requested.connect(self._on_search_requested)
        self.window.back_requested.connect(self._on_back)
        self.engine.search_results_ready.connect(self._on_search_results)
        self.engine.album_data_ready.connect(self._on_album_data)
        self.engine.album_refresh_ready.connect(self._on_album_refresh)
        self.engine.artist_data_ready.connect(self._on_artist_data)

        self.player.position_changed.connect(self._on_position_changed)
        self.player.playback_state_changed.connect(self._on_playback_state_changed)
        self.player.track_ended.connect(self._on_track_ended)
        self.player.playback_error.connect(self._on_playback_error)

        self.window.play_pause_requested.connect(self._on_play_pause_clicked)
        self.window.previous_requested.connect(self._on_prev_clicked)
        self.window.next_requested.connect(self._on_next_clicked)
        self.window.volume_changed.connect(self._on_volume_changed)
        self.window.progress_moved.connect(self._on_progress_moved)
        self.window.seek_requested.connect(self._on_seek_requested)
        if self.mpris is not None:
            self.mpris.command_requested.connect(self._on_mpris_command)
            self.mpris.set_position_requested.connect(self._on_mpris_set_position)
            self.mpris.volume_requested.connect(self._on_mpris_volume)

    def _setup_player(self):
        volume = self.window.get_volume()
        self.player.set_volume(volume)
        if self.mpris is not None:
            self.mpris.set_volume(volume / 100)

    def _on_window_closing(self):
        self._save_session()
        self.engine.cleanup()
        self.player.cleanup()

    def _save_session(self):
        """Save the queue album, track index, and position for the next start."""
        settings = QSettings()
        album_key = self._queue_album_key or self._view_album_key
        if album_key is None:
            settings.remove("session")
            settings.sync()
            return
        band_id, tralbum_id, tralbum_type = album_key
        if band_id is None or tralbum_id is None:
            return
        index = self._queue.index if self._queue.index >= 0 else 0
        position = self.player.get_time() if self._queue.index >= 0 else 0
        settings.setValue("session/band_id", int(band_id))
        settings.setValue("session/tralbum_id", int(tralbum_id))
        settings.setValue("session/tralbum_type", str(tralbum_type))
        settings.setValue("session/queue_index", int(index))
        settings.setValue("session/position_ms", max(0, int(position)))
        nav_stack = self._album_nav_stack or ["search", "album"]
        settings.setValue("session/nav_stack", "|".join(nav_stack))
        settings.setValue("session/search_query", self._last_query)
        settings.sync()

    def restore_session(self):
        """Reopen the last album and queue. Stay paused."""
        settings = QSettings()
        band_id = settings.value("session/band_id")
        tralbum_id = settings.value("session/tralbum_id")
        if band_id is None or tralbum_id is None:
            return
        try:
            band_id = int(band_id)
            tralbum_id = int(tralbum_id)
            index = int(settings.value("session/queue_index", 0))
            position = int(settings.value("session/position_ms", 0))
        except (TypeError, ValueError):
            return
        tralbum_type = str(settings.value("session/tralbum_type", "a"))
        raw_stack = settings.value("session/nav_stack", "")
        if isinstance(raw_stack, list):
            parts = [str(part) for part in raw_stack]
        else:
            parts = str(raw_stack or "").replace(",", "|").split("|")
        stack = [part.strip() for part in parts if part.strip() in ("search", "artist", "album")]
        if not stack or stack[0] != "search":
            stack = ["search"]
        if stack[-1] != "album":
            stack.append("album")
        self._restore_nav_stack = stack
        raw_query = settings.value("session/search_query", "")
        if isinstance(raw_query, list):
            raw_query = ",".join(str(part) for part in raw_query)
        self._last_query = str(raw_query or "")
        self._current_band_id = band_id
        self._current_tralbum_id = tralbum_id
        self._current_tralbum_type = tralbum_type
        self._restore_index = max(0, index)
        self._resume_position_ms = max(0, position)
        navigation_id = self._begin_navigation()
        self._restoring_session = True
        self.engine.get_album_data(
            band_id,
            tralbum_id,
            tralbum_type,
            navigation_id=navigation_id,
        )

    def _begin_navigation(self) -> int:
        self._navigation_id += 1
        self._restoring_session = False
        return self._navigation_id

    def _is_current_navigation(self, navigation_id: int | None) -> bool:
        return navigation_id is None or navigation_id == self._navigation_id

    def _on_search_requested(self, query: str):
        navigation_id = self._begin_navigation()
        self._nav_stack = ['search']
        self._last_query = query
        self.window.clear_results()
        self.window.show_search_loading()
        self.engine.search(query, navigation_id=navigation_id)

    def _on_search_results(
        self,
        success: bool,
        results: list,
        error: str = "",
        navigation_id: int | None = None,
    ):
        if not self._is_current_navigation(navigation_id):
            return
        self.window.search_finished()

        if not success:
            self.window.show_search_error(
                error or "Search failed",
                self._retry_search,
            )
            return

        self._search_results = {'album': [], 'track': [], 'artist': []}

        for result in results:
            result_type = result.get('type', 'album')
            if result_type in self._search_results:
                self._search_results[result_type].append(result)

        self.window.clear_results()

        if not any(self._search_results.values()):
            self.window.show_search_results()
            self.window.show_search_placeholder(f'No results for "{self._last_query}"')
            return

        for result_type in ['album', 'track', 'artist']:
            if self._search_results[result_type]:
                self._display_search_section(result_type)

        self.window.show_search_results()

    def _display_search_section(self, result_type: str):
        items = self._search_results[result_type]
        self.window.add_search_section(result_type)

        for result in items:
            card = self.window.add_album_to_results(
                result['title'],
                result['artist'],
                result.get('image_url') or None,
                result_type
            )
            if card:
                card.set_click_data(result['band_id'], result['id'], result_type)
                card.clicked.connect(self._on_result_clicked)

    def _on_result_clicked(self, band_id, item_id, result_type):
        if result_type == 'album':
            self._on_album_clicked(band_id, item_id, 'a')
        elif result_type == 'track':
            self._on_album_clicked(band_id, item_id, 't')
        elif result_type == 'artist':
            self._on_artist_clicked(band_id)

    def _on_album_clicked(self, band_id, tralbum_id, tralbum_type='a'):
        navigation_id = self._begin_navigation()
        self._current_band_id = band_id
        self._current_tralbum_id = tralbum_id
        self._current_tralbum_type = tralbum_type
        self.window.show_tracklist_placeholder("Loading tracklist...")
        self.engine.get_album_data(
            band_id,
            tralbum_id,
            tralbum_type,
            navigation_id=navigation_id,
        )

    def _on_artist_clicked(self, band_id):
        navigation_id = self._begin_navigation()
        self._current_band_id = band_id
        self.window.show_discography_placeholder("Loading discography...")
        self.engine.get_artist_data(band_id, navigation_id=navigation_id)

    def _on_album_data(
        self,
        success: bool,
        data: dict,
        error: str = "",
        navigation_id: int | None = None,
    ):
        if not self._is_current_navigation(navigation_id):
            return
        if success:
            if self._restoring_session:
                self._restoring_session = False
                self._restore_album(data)
                return
            self._display_album(data)
        else:
            if self._restoring_session:
                self._restoring_session = False
                self._resume_position_ms = None
                QSettings().remove("session")
            self.window.show_tracklist_error(
                error or "Failed to load album",
                self._retry_album,
            )

    def _on_album_refresh(
        self,
        success: bool,
        data: dict,
        error: str = "",
        request_id: int | None = None,
    ):
        if (
            self._pending_queue_refresh_id is None
            or request_id != self._pending_queue_refresh_id
        ):
            return
        self._pending_queue_refresh_id = None
        if not success:
            self._show_playback_error(error)
            return
        self._refresh_queue_urls(data)
        track = self._queue.current()
        if track and track.get('url'):
            self._play_current()
        else:
            self._show_playback_error()

    def _on_artist_data(
        self,
        success: bool,
        data: dict,
        error: str = "",
        navigation_id: int | None = None,
    ):
        if not self._is_current_navigation(navigation_id):
            return
        if success:
            self._display_artist_discography(data)
        else:
            self.window.show_discography_error(
                error or "Failed to load artist",
                self._retry_artist,
            )

    def _retry_search(self):
        self._on_search_requested(self._last_query)

    def _retry_album(self):
        if self._current_band_id is None or self._current_tralbum_id is None:
            return
        self._on_album_clicked(
            self._current_band_id,
            self._current_tralbum_id,
            self._current_tralbum_type,
        )

    def _retry_artist(self):
        if self._current_band_id is not None:
            self._on_artist_clicked(self._current_band_id)

    def _display_album(self, data: dict):
        album_title = data.get('title', 'Unknown Album')
        self.window.set_album_title(album_title)
        self._current_album_title = album_title
        self._current_artist = data.get('artist', '')

        self.window.clear_tracklist()

        art_id = data.get('art_id')
        self._current_art_url = BandcampAPI.image_url(art_id, "16") if art_id else ""

        track_list = data.get('tracks', [])
        self._view_tracks = []
        for i, track in enumerate(track_list, 1):
            title = track.get('title', 'Unknown')
            duration_ms = int(track.get('duration', 0))
            duration_str = self._format_duration(duration_ms)
            url = track.get('url', '')

            self._view_tracks.append({
                'track_id': track.get('track_id'),
                'title': title,
                'url': url,
                'duration': duration_ms,
                'track_num': i,
            })

            track_widget = self.window.add_track_to_tracklist(i, title, duration_str, streamable=bool(url))
            track_widget.clicked.connect(self._play_track)

        if not track_list:
            self.window.show_tracklist_placeholder("No tracks to play")
        self.window.set_album_cover(self._current_art_url)

        self._view_album_key = (self._current_band_id, self._current_tralbum_id, self._current_tralbum_type)
        self.window.highlight_track(-1)
        self._nav_stack.append('album')
        self._album_nav_stack = list(self._nav_stack)
        self.window.show_tracklist()

    def _restore_album(self, data: dict):
        """Show the saved album and queue. Keep playback paused."""
        self._display_album(data)
        if self._restore_nav_stack:
            self._nav_stack = list(self._restore_nav_stack)
            self._album_nav_stack = list(self._nav_stack)
        if not self._view_tracks:
            self._resume_position_ms = None
            return
        index = min(self._restore_index, len(self._view_tracks) - 1)
        album = {
            'title': self._current_album_title,
            'artist': self._current_artist,
            'art_url': self._current_art_url,
        }
        self._queue.load(self._view_tracks, index, album=album)
        self._queue_album_key = self._view_album_key
        self.window.highlight_track(index)
        track = self._queue.current()
        if track is None:
            self._resume_position_ms = None
            return
        position = self._resume_position_ms or 0
        duration = int(track.get('duration', 0))
        if duration > 0 and position >= duration:
            position = 0
        self._resume_position_ms = position
        self.window.set_current_track(track['title'])
        self.window.set_current_artist(self._current_artist)
        self.window.set_time(position, duration)
        if duration > 0:
            self.window.set_progress(position, duration)
        self._mpris_track_changed(track, playing=False)
        self._update_mpris_navigation()

    def _display_artist_discography(self, data: dict):
        artist_name = data.get('name', 'Unknown Artist')
        self.window.set_artist_name(artist_name)
        self.window.set_artist_bio(data.get('bio', ''))

        self.window.clear_discography()

        image_url = data.get('image_url')

        band_id = self._current_band_id
        albums = data.get('albums', [])
        for album in albums:
            title = album.get('title', 'Unknown')
            album_image = album.get('image_url')
            album_type = album.get('item_type', 'album')

            card = self.window.add_discography_album(title, album_image, album_type)
            if card and album.get('item_id'):
                card.set_click_data(band_id, album['item_id'], album_type)
                card.clicked.connect(self._on_album_clicked)

        if not albums:
            self.window.show_discography_placeholder("No releases found")
        self.window.set_artist_image(image_url)

        if self._nav_stack[-1:] != ['artist']:
            self._nav_stack.append('artist')
        self.window.show_artist_discography()

    def _on_back(self):
        self._begin_navigation()
        if len(self._nav_stack) > 1:
            self._nav_stack.pop()
        target = self._nav_stack[-1] if self._nav_stack else 'search'
        if target == 'artist':
            if self._current_band_id is not None:
                self._on_artist_clicked(self._current_band_id)
            else:
                self.window.show_artist_discography()
            return
        self._nav_stack = ['search']
        if any(self._search_results.values()):
            self.window.show_search_results()
        elif self._last_query:
            self._on_search_requested(self._last_query)
        else:
            self.window.show_search_placeholder("Search for artists, albums, or tracks")

    def _play_track(self, index: int):
        if not 0 <= index < len(self._view_tracks):
            return
        track = self._view_tracks[index]
        if not track.get('url'):
            self.window.show_status("This track is not available for streaming")
            return
        self._reset_queue_refresh()
        album = {
            'title': self._current_album_title,
            'artist': self._current_artist,
            'art_url': self._current_art_url,
        }
        self._queue.load(self._view_tracks, index, album=album)
        self._queue_album_key = self._view_album_key
        self._play_current()

    def _play_current(self, start_ms: int | None = None):
        self._resume_position_ms = None
        track = self._queue.current()
        if track is None:
            return
        if not track.get('url'):
            self.window.show_status("This track is not available for streaming")
            return
        if self.player.load_and_play(track['url'], start_ms=start_ms) is False:
            self._on_playback_error()
            return
        self._playing = True
        album = self._queue.album
        artist = album.get('artist', self._current_artist)
        self.window.set_current_track(track['title'])
        self.window.set_current_artist(artist)
        if self._queue_album_key == self._view_album_key:
            self.window.highlight_track(self._queue.index)
        else:
            self.window.highlight_track(-1)
        self._mpris_track_changed(track)
        self._update_mpris_navigation()

    def _start_or_resume(self):
        if self._resume_position_ms is not None:
            self._play_current(start_ms=self._resume_position_ms)
            return
        if self._queue.current() is not None:
            if self.player.play() is False:
                self._on_playback_error()
                return
            self._playing = True
            self._set_mpris_playing(True)
            return
        if self._queue.tracks:
            self._reset_queue_refresh()
            self._queue.load(self._queue.tracks, 0, album=self._queue.album)
            self._play_current()
        elif self._view_tracks:
            self._play_track(0)

    def _mpris_track_changed(self, track: dict, playing: bool = True):
        if self.mpris is None:
            return
        album = self._queue.album
        self.mpris.set_track(
            track['title'],
            artist=album.get('artist', self._current_artist) or "",
            album=album.get('title', self._current_album_title) or "",
            duration_ms=track.get('duration', 0),
            art_url=album.get('art_url', self._current_art_url) or "",
        )
        self.mpris.set_playback("Playing" if playing else "Paused")

    def _find_playable(self, step: int) -> int | None:
        index = self._queue.index + step
        while 0 <= index < len(self._queue.tracks):
            if self._queue.tracks[index].get('url'):
                return index
            index += step
        return None

    def _update_mpris_navigation(self):
        if self.mpris is not None:
            self.mpris.set_navigation(
                self._find_playable(1) is not None,
                self._find_playable(-1) is not None,
            )

    def _on_mpris_command(self, command: str, arg: int):
        handler = self._mpris_commands.get(command)
        if handler is not None:
            handler(arg)

    def _setup_mpris_commands(self) -> dict:
        return {
            "play": self._mpris_play,
            "pause": self._mpris_pause,
            "play_pause": lambda arg: self._on_play_pause_clicked(),
            "next": lambda arg: self._on_next_clicked(),
            "previous": lambda arg: self._on_prev_clicked(),
            "stop": self._mpris_stop,
            "seek": self._mpris_seek,
            "raise": self._mpris_raise,
            "quit": lambda arg: self.window.quit(),
        }

    def _mpris_play(self, arg):
        self._start_or_resume()

    def _mpris_pause(self, arg):
        self.player.pause()
        self._playing = False
        self._set_mpris_playing(False)

    def _mpris_stop(self, arg):
        self.player.stop()
        self._playing = False
        if self.mpris is not None:
            self.mpris.set_position_ms(0)
            self.mpris.set_playback("Stopped")

    def _mpris_seek(self, arg):
        current = self.player.get_time()
        self._seek_to_ms(current + arg // 1000)

    def _on_mpris_set_position(self, track_id: str, position: int):
        if self.mpris is None or not self.mpris.is_current_track(track_id):
            return
        self._seek_to_ms(position // 1000)

    def _seek_to_ms(self, position_ms: int):
        position_ms = max(0, position_ms)
        duration = self.player.get_length()
        if duration > 0:
            position_ms = min(position_ms, duration)
        self.player.set_position(position_ms)
        self._mpris_seeked()

    def _mpris_raise(self, arg):
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _on_mpris_volume(self, volume: float):
        value = int(volume * 100)
        self.player.set_volume(value)
        self.window.set_volume(value)

    def _mpris_seeked(self):
        if self.mpris is not None:
            self.mpris.emit_seeked(self.player.get_time())

    def _set_mpris_playing(self, playing: bool):
        if self.mpris is not None:
            self.mpris.set_playback("Playing" if playing else "Paused")

    def _on_play_pause_clicked(self):
        if self._playing:
            self.player.pause()
            self._playing = False
            self._set_mpris_playing(False)
        else:
            self._start_or_resume()

    def _on_prev_clicked(self):
        if self.player.get_time() > 3000:
            self.player.set_position(0)
            self._mpris_seeked()
        else:
            index = self._find_playable(-1)
            if index is not None:
                self._queue.select(index)
                self._reset_queue_refresh()
                self._play_current()
            else:
                self.player.set_position(0)

    def _on_next_clicked(self):
        index = self._find_playable(1)
        if index is not None:
            self._queue.select(index)
            self._reset_queue_refresh()
            self._play_current()
        elif self._queue.has_next():
            self.window.show_status("No playable tracks after this one")

    def _on_volume_changed(self, value: int):
        self.player.set_volume(value)
        if self.mpris is not None:
            self.mpris.set_volume(value / 100)

    def _on_position_changed(self, position: int):
        duration = self.player.get_length()
        if not self.window.is_progress_slider_down():
            self.window.set_progress(position, duration)
        self.window.set_time(position, duration)
        if self.mpris is not None:
            self.mpris.set_position_ms(position)

    def _on_playback_state_changed(self, state):
        self._playing = state == 1
        self.window.set_play_state(self._playing)

    def _on_track_ended(self):
        self._reset_queue_refresh()
        index = self._find_playable(1)
        if index is not None:
            self._queue.select(index)
            self._play_current()
        else:
            self._queue.reset()
            self._playing = False
            self.window.set_play_state(False)
            self._update_mpris_navigation()
            if self.mpris is not None:
                self.mpris.set_playback("Stopped")

    def _reset_queue_refresh(self):
        self._pending_queue_refresh_id = None
        self._retried_track_key = None

    def _show_playback_error(self, message: str = "Playback error"):
        self.window.show_status(message or "Playback error", timeout_ms=0)

    def _on_playback_error(self):
        self._playing = False
        self.window.set_play_state(False)
        self._set_mpris_playing(False)
        if self._queue_album_key is None or self._queue.index < 0:
            self._show_playback_error()
            return
        if self._pending_queue_refresh_id is not None:
            return
        retry_key = (self._queue_album_key, self._queue.index)
        if self._retried_track_key == retry_key:
            self._show_playback_error()
            return
        self._retried_track_key = retry_key
        self._queue_refresh_id += 1
        request_id = self._queue_refresh_id
        self._pending_queue_refresh_id = request_id
        band_id, tralbum_id, tralbum_type = self._queue_album_key
        self.engine.refresh_album_data(
            band_id,
            tralbum_id,
            tralbum_type,
            request_id=request_id,
        )

    def _refresh_queue_urls(self, data: dict):
        """Replace stream URLs with matching fresh URLs.

        Tracks without a fresh stream become unstreamable.
        """
        fresh_urls = {
            track.get('track_id'): track.get('url', '')
            for track in data.get('tracks', [])
            if track.get('track_id') is not None
        }
        for track in self._queue.tracks:
            track['url'] = fresh_urls.get(track.get('track_id'), '')
        if self._queue_album_key == self._view_album_key:
            self._view_tracks = self._queue.tracks

    def _on_progress_moved(self, position: int):
        self.player.set_position(position)
        self._mpris_seeked()

    def _on_seek_requested(self, offset_ms: int):
        current = self.player.get_time()
        self.player.set_position(max(0, current + offset_ms))
        self._mpris_seeked()

    def _format_duration(self, ms: int) -> str:
        seconds = ms // 1000
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes}:{seconds:02d}"
