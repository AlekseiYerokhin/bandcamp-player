import pytest

pytest.importorskip("PySide6.QtWidgets")


def test_api_smoke_rejects_empty_results(monkeypatch):
    from bandcamp_player.core.bandcamp_api import BandcampAPI
    from main import _api_smoke

    monkeypatch.setattr(BandcampAPI, "search", lambda self, query: [])
    with pytest.raises(SystemExit, match="no results"):
        _api_smoke()


def test_api_smoke_rejects_missing_fields(monkeypatch):
    from bandcamp_player.core.bandcamp_api import BandcampAPI
    from main import _api_smoke

    monkeypatch.setattr(
        BandcampAPI,
        "search",
        lambda self, query: [{"type": "album", "title": "X"}],
    )
    with pytest.raises(SystemExit, match="missing result field"):
        _api_smoke()


def test_api_smoke_accepts_valid_results(monkeypatch, capsys):
    from bandcamp_player.core.bandcamp_api import BandcampAPI
    from main import _api_smoke

    monkeypatch.setattr(
        BandcampAPI,
        "search",
        lambda self, query: [
            {"type": "album", "title": "X", "band_id": 1, "id": 2},
        ],
    )
    _api_smoke()
    assert "API SMOKE OK: 1 results" in capsys.readouterr().out
