import json
import threading
import time
from typing import ClassVar

from curl_cffi import requests as curl_requests

_RETRYABLE_STATUS = (429, 500, 502, 503, 504)


class BandcampAPIError(Exception):
    pass


class BandcampChallengeError(BandcampAPIError):
    """Bandcamp returned the CDN challenge page instead of JSON."""


class BandcampAPI:
    BASE_URL = "https://bandcamp.com/api"
    HEADERS: ClassVar[dict[str, str]] = {
        "Accept": "application/json",
    }
    # Fastly allowlists TLS fingerprints. The newest Chrome fingerprint is
    # challenged, so start with a known-good one and keep fallbacks.
    IMPERSONATIONS: ClassVar[tuple[str, ...]] = (
        "chrome131",
        "chrome136",
        "chrome124",
        "chrome120",
        "safari",
        "firefox",
    )
    MIN_INTERVAL = 0.3
    _last_call_time = 0.0
    _throttle_lock = threading.Lock()

    def __init__(self):
        self._impersonate: str | None = None

    def _session(self, impersonate: str):
        # Chrome TLS impersonation is required: Bandcamp's Fastly CDN bounces
        # plain TLS clients (JA3/JA4 fingerprint gate) with a JS challenge.
        return curl_requests.Session(impersonate=impersonate)

    def _candidates(self) -> tuple[str, ...]:
        if self._impersonate:
            return (self._impersonate, *(
                item for item in self.IMPERSONATIONS if item != self._impersonate
            ))
        return self.IMPERSONATIONS

    def _get(self, path, params=None):
        return self._request("get", self.BASE_URL + path, params=params)

    def _post(self, path, payload):
        return self._request("post", self.BASE_URL + path, json=payload)

    def _throttle(self):
        with self._throttle_lock:
            elapsed = time.monotonic() - type(self)._last_call_time
            if elapsed < self.MIN_INTERVAL:
                time.sleep(self.MIN_INTERVAL - elapsed)
            type(self)._last_call_time = time.monotonic()

    def _request(self, method, url, **kwargs):
        self._throttle()
        last_error: BandcampAPIError | None = None
        for impersonate in self._candidates():
            try:
                with self._session(impersonate) as session:
                    data = self._request_once(
                        getattr(session, method), url, kwargs, attempts=1
                    )
            except BandcampChallengeError as e:
                last_error = e
                continue
            self._impersonate = impersonate
            if not isinstance(data, dict):
                raise BandcampAPIError("API response must be a JSON object")
            if data.get("error"):
                raise BandcampAPIError(data.get("error_message") or "API error")
            return data
        if last_error is not None:
            raise last_error
        raise BandcampAPIError("No TLS fingerprint accepted by Bandcamp")

    @staticmethod
    def _is_challenge(body: str) -> bool:
        return "Client Challenge" in body or "_fs-ch-" in body

    def _request_once(self, send, url, kwargs, attempts):
        try:
            resp = send(url, headers=self.HEADERS, timeout=15, **kwargs)
        except curl_requests.RequestsError as e:
            if attempts > 0:
                time.sleep(1.0)
                return self._request_once(send, url, kwargs, attempts - 1)
            raise BandcampAPIError(f"Network error: {e}") from e
        if resp.status_code in _RETRYABLE_STATUS and attempts > 0:
            time.sleep(1.0)
            return self._request_once(send, url, kwargs, attempts - 1)

        body = resp.text or ""
        snippet = body[:200] or "<empty body>"
        content_type = resp.headers.get("Content-Type", "")
        if not 200 <= resp.status_code < 300:
            if self._is_challenge(body):
                raise BandcampChallengeError(
                    f"CDN challenge from {url}: HTTP {resp.status_code}, "
                    f"{content_type}, body: {snippet!r}"
                )
            raise BandcampAPIError(
                f"HTTP {resp.status_code} from {url}: "
                f"{content_type}, body: {snippet!r}"
            )
        try:
            return json.loads(body)
        except ValueError as e:
            if self._is_challenge(body):
                raise BandcampChallengeError(
                    f"CDN challenge from {url}: HTTP {resp.status_code}, "
                    f"{content_type}, body: {snippet!r}"
                ) from e
            raise BandcampAPIError(
                f"Non-JSON response from {url}: "
                f"HTTP {resp.status_code}, {content_type}, "
                f"body: {snippet!r}"
            ) from e

    def tralbum_details(self, band_id, tralbum_id, tralbum_type="a"):
        code = "t" if tralbum_type in ("t", "track") else "a"
        data = self._get("/mobile/25/tralbum_details", {
            "band_id": band_id,
            "tralbum_id": tralbum_id,
            "tralbum_type": code,
        })
        return self._normalize_tralbum(data)

    def band_details(self, band_id):
        data = self._post("/mobile/24/band_details", {"band_id": band_id})
        return self._normalize_band(data)

    def search(self, query, include_tracks=False):
        data = self._get("/fuzzysearch/2/app_autocomplete", {
            "q": query,
            "param_with_locations": "true",
        })
        return self._normalize_search(data, include_tracks)

    @staticmethod
    def image_url(art_id, suffix="10"):
        if not art_id:
            return ""
        return f"https://f4.bcbits.com/img/a{art_id}_{suffix}.jpg"

    @staticmethod
    def _band_image_url(image_id, suffix="10"):
        if not image_id:
            return ""
        return f"https://f4.bcbits.com/img/{int(image_id):010d}_{suffix}.jpg"

    @staticmethod
    def _require_dict(value, label):
        if not isinstance(value, dict):
            raise BandcampAPIError(f"Invalid {label}: expected an object")
        return value

    @staticmethod
    def _require_list(value, label):
        if not isinstance(value, list):
            raise BandcampAPIError(f"Invalid {label}: expected a list")
        return value

    @staticmethod
    def _normalize_tralbum(data):
        data = BandcampAPI._require_dict(data, "tralbum response")
        tracks = []
        track_items = BandcampAPI._require_list(data.get("tracks", []), "tracks")
        for track in track_items:
            track = BandcampAPI._require_dict(track, "track")
            streaming = BandcampAPI._require_dict(
                track.get("streaming_url") or {},
                "streaming_url",
            )
            try:
                duration = int((track.get("duration") or 0) * 1000)
            except (TypeError, ValueError) as e:
                raise BandcampAPIError("Invalid track duration") from e
            tracks.append({
                "track_id": track.get("track_id"),
                "title": track.get("title", "Unknown"),
                "track_num": track.get("track_num", 0),
                "duration": duration,
                "url": streaming.get("mp3-128", ""),
            })
        return {
            "title": data.get("title", "Unknown Album"),
            "artist": data.get("tralbum_artist") or data.get("band_name", "Unknown Artist"),
            "art_id": data.get("art_id"),
            "bandcamp_url": data.get("bandcamp_url", ""),
            "tracks": tracks,
        }

    @staticmethod
    def _normalize_band(data):
        data = BandcampAPI._require_dict(data, "band response")
        albums = []
        items = BandcampAPI._require_list(data.get("discography", []), "discography")
        for item in items:
            item = BandcampAPI._require_dict(item, "discography item")
            try:
                image_url = BandcampAPI.image_url(item.get("art_id"), "9")
            except (TypeError, ValueError) as e:
                raise BandcampAPIError("Invalid album image id") from e
            albums.append({
                "title": item.get("title", "Unknown"),
                "item_id": item.get("item_id"),
                "item_type": item.get("item_type", "album"),
                "image_url": image_url,
                "release_date": item.get("release_date", ""),
            })
        try:
            band_image_url = BandcampAPI._band_image_url(data.get("bio_image_id"))
        except (TypeError, ValueError) as e:
            raise BandcampAPIError("Invalid band image id") from e
        return {
            "name": data.get("name", "Unknown Artist"),
            "bio": data.get("bio", ""),
            "image_url": band_image_url,
            "albums": albums,
        }

    @staticmethod
    def _normalize_search(data, include_tracks):
        data = BandcampAPI._require_dict(data, "search response")
        results = []
        items = BandcampAPI._require_list(data.get("results", []), "results")
        for item in items:
            item = BandcampAPI._require_dict(item, "search result")
            item_type = item.get("type")
            if item_type == "b":
                results.append({
                    "type": "artist",
                    "title": item.get("name", ""),
                    "artist": item.get("location") or "",
                    "band_id": item.get("id"),
                    "id": item.get("id"),
                    "image_url": item.get("img", ""),
                    "url": item.get("url", ""),
                })
            elif item_type == "a":
                results.append({
                    "type": "album",
                    "title": item.get("name", ""),
                    "artist": item.get("band_name") or "",
                    "band_id": item.get("band_id"),
                    "id": item.get("id"),
                    "image_url": BandcampAPI.image_url(item.get("art_id"), "9"),
                    "url": item.get("url", ""),
                })
            elif item_type == "t" and include_tracks:
                results.append({
                    "type": "track",
                    "title": item.get("name", ""),
                    "artist": item.get("band_name") or "",
                    "band_id": item.get("band_id"),
                    "id": item.get("id"),
                    "image_url": BandcampAPI.image_url(item.get("art_id"), "9"),
                    "url": item.get("url", ""),
                })
        return results
