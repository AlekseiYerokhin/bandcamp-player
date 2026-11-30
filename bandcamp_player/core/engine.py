import logging
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, Signal

from .bandcamp_api import BandcampAPI, BandcampAPIError

logger = logging.getLogger(__name__)


class BandcampEngine(QObject):
    album_data_ready = Signal(bool, dict, str, int)
    album_refresh_ready = Signal(bool, dict, str, int)
    search_results_ready = Signal(bool, list, str, int)
    artist_data_ready = Signal(bool, dict, str, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._api = BandcampAPI()
        self._navigation_id = 0
        self._album_refresh_id = 0
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="engine")

    def cleanup(self):
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _navigation_request_id(self, navigation_id):
        if navigation_id is None:
            self._navigation_id += 1
        else:
            self._navigation_id = navigation_id
        return self._navigation_id

    def search(self, query, navigation_id=None):
        navigation_id = self._navigation_request_id(navigation_id)
        self._executor.submit(self._search_worker, query, navigation_id)

    def get_artist_data(self, band_id, navigation_id=None):
        navigation_id = self._navigation_request_id(navigation_id)
        self._executor.submit(self._artist_worker, band_id, navigation_id)

    def get_album_data(self, band_id, tralbum_id, tralbum_type="a", navigation_id=None):
        navigation_id = self._navigation_request_id(navigation_id)
        self._executor.submit(
            self._album_worker,
            band_id,
            tralbum_id,
            tralbum_type,
            navigation_id,
        )

    def refresh_album_data(
        self,
        band_id,
        tralbum_id,
        tralbum_type="a",
        request_id=None,
    ):
        if request_id is None:
            self._album_refresh_id += 1
        else:
            self._album_refresh_id = request_id
        self._executor.submit(
            self._album_refresh_worker,
            band_id,
            tralbum_id,
            tralbum_type,
            self._album_refresh_id,
        )

    def _search_worker(self, query, navigation_id):
        ok, results, error = True, None, ""
        try:
            results = self._api.search(query, include_tracks=True)
        except BandcampAPIError as e:
            ok, error = False, str(e)
            logger.error("Search failed: %s", e)
        except Exception as e:
            ok, error = False, str(e)
            logger.exception("Unexpected error during search")
        if navigation_id == self._navigation_id:
            self.search_results_ready.emit(
                ok,
                results if ok else [],
                error,
                navigation_id,
            )

    def _artist_worker(self, band_id, navigation_id):
        ok, data, error = True, None, ""
        try:
            data = self._api.band_details(band_id)
        except BandcampAPIError as e:
            ok, error = False, str(e)
            logger.error("Artist fetch failed: %s", e)
        except Exception as e:
            ok, error = False, str(e)
            logger.exception("Unexpected error during artist fetch")
        if navigation_id == self._navigation_id:
            self.artist_data_ready.emit(
                ok,
                data if ok else {},
                error,
                navigation_id,
            )

    def _fetch_album(self, band_id, tralbum_id, tralbum_type):
        try:
            data = self._api.tralbum_details(band_id, tralbum_id, tralbum_type)
            return True, data, ""
        except BandcampAPIError as e:
            logger.error("Album fetch failed: %s", e)
            return False, {}, str(e)
        except Exception as e:
            logger.exception("Unexpected error during album fetch")
            return False, {}, str(e)

    def _album_worker(self, band_id, tralbum_id, tralbum_type, navigation_id):
        ok, data, error = self._fetch_album(band_id, tralbum_id, tralbum_type)
        if navigation_id == self._navigation_id:
            self.album_data_ready.emit(ok, data, error, navigation_id)

    def _album_refresh_worker(
        self,
        band_id,
        tralbum_id,
        tralbum_type,
        request_id,
    ):
        ok, data, error = self._fetch_album(band_id, tralbum_id, tralbum_type)
        if request_id == self._album_refresh_id:
            self.album_refresh_ready.emit(ok, data, error, request_id)
