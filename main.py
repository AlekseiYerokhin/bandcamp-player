import logging
import os
import signal
import sys

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from bandcamp_player.core.controller import Controller
from bandcamp_player.mpris import MprisService
from bandcamp_player.ui.main_window import MainWindow

_API_SMOKE_FIELDS = ("type", "title", "band_id", "id")


def _api_smoke():
    from bandcamp_player.core.bandcamp_api import BandcampAPI

    data = BandcampAPI().search("chamber")
    if not isinstance(data, list) or not data:
        raise SystemExit("API SMOKE FAILED: no results")
    for item in data:
        if not isinstance(item, dict):
            raise SystemExit("API SMOKE FAILED: invalid result type")
        if any(item.get(field) is None for field in _API_SMOKE_FIELDS):
            raise SystemExit("API SMOKE FAILED: missing result field")
    print(f"API SMOKE OK: {len(data)} results")


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if os.environ.get("BANDCAMP_API_SMOKE"):
        _api_smoke()
        return
    app = QApplication(sys.argv)
    QCoreApplication.setOrganizationName("bandcamp-player")
    QCoreApplication.setApplicationName("bandcamp-player")
    mpris = MprisService()
    mpris.startup_failed.connect(
        lambda message: logging.getLogger(__name__).warning("MPRIS unavailable: %s", message)
    )
    mpris.start()
    window = MainWindow()
    controller = Controller(window, mpris=mpris)
    window.show()
    window.raise_()
    window.activateWindow()
    controller.restore_session()

    def handle_sigint(*args):
        controller.engine.cleanup()
        controller.player.cleanup()
        for _ in range(3):
            app.processEvents(QEventLoop.ProcessEventsFlag.AllEvents)
        app.quit()

    signal.signal(signal.SIGINT, handle_sigint)

    timer = QTimer()
    timer.start(200)
    timer.timeout.connect(lambda: None)

    result = app.exec()

    controller.engine.cleanup()
    controller.player.cleanup()
    mpris.stop()
    sys.exit(result)


if __name__ == "__main__":
    main()
