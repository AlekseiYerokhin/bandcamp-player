import shiboken6
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, Qt
from PySide6.QtGui import QPixmap, QPixmapCache
from PySide6.QtNetwork import QNetworkReply
from PySide6.QtWidgets import QLabel

from bandcamp_player.ui.image_loader import ImageLoader


class FakeReply(QObject):
    def __init__(self, data=b"", error=QNetworkReply.NetworkError.NoError):
        super().__init__()
        self._data = data
        self._error = error
        self.deleted = False

    def error(self):
        return self._error

    def readAll(self):
        return QByteArray(self._data)

    def deleteLater(self):
        self.deleted = True


def png_bytes():
    pixmap = QPixmap(8, 8)
    pixmap.fill(Qt.GlobalColor.red)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(data)


def test_successful_image_reply_applies_and_caches(qtbot):
    QPixmapCache.clear()
    loader = ImageLoader()
    label = QLabel()
    qtbot.addWidget(label)
    url = "https://example.invalid/image-ok.png"
    reply = FakeReply(png_bytes())
    loader._pending[reply] = (url, label, 40, "search")

    loader._on_finished(reply)

    cached = QPixmap()
    assert label.pixmap().isNull() is False
    assert QPixmapCache.find(url, cached) is True
    assert reply.deleted is True


def test_failed_image_reply_leaves_neutral_label(qtbot):
    loader = ImageLoader()
    label = QLabel()
    qtbot.addWidget(label)
    reply = FakeReply(error=QNetworkReply.NetworkError.ContentNotFoundError)
    loader._pending[reply] = ("https://invalid/fail.png", label, 40, "search")

    loader._on_finished(reply)

    assert label.pixmap().isNull()
    assert reply.deleted is True


def test_deleted_image_label_is_ignored(qtbot):
    QPixmapCache.clear()
    loader = ImageLoader()
    label = QLabel()
    shiboken6.delete(label)
    reply = FakeReply(png_bytes())
    loader._pending[reply] = ("https://invalid/deleted.png", label, 40, "search")

    loader._on_finished(reply)

    assert reply.deleted is True


def test_cached_image_skips_network(qtbot, monkeypatch):
    QPixmapCache.clear()
    loader = ImageLoader()
    label = QLabel()
    qtbot.addWidget(label)
    url = "https://example.invalid/cached.png"
    pixmap = QPixmap(8, 8)
    pixmap.fill(Qt.GlobalColor.blue)
    QPixmapCache.insert(url, pixmap)
    monkeypatch.setattr(
        loader._manager,
        "get",
        lambda request: (_ for _ in ()).throw(AssertionError("network request")),
    )

    loader.load(url, label, 40, group="search")

    assert label.pixmap().isNull() is False
