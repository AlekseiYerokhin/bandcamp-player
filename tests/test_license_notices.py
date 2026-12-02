from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_static_notice_copies_match():
    for name in ("THIRD_PARTY_NOTICES.md", "SOURCE_OFFER.md"):
        root = (ROOT / name).read_text()
        packaged = (ROOT / "bandcamp_player" / "licenses" / name).read_text()
        assert packaged == root


def test_common_license_texts_are_packaged():
    common = ROOT / "bandcamp_player" / "licenses" / "common"
    for name in (
        "GPL-2.0.txt",
        "GPL-3.0.txt",
        "LGPL-2.1.txt",
        "LGPL-3.0.txt",
        "PYTHON-3.10.txt",
    ):
        assert (common / name).is_file()


def test_NOTICE_FILES_name_core_components():
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text()
    for component in (
        "PySide6",
        "Qt",
        "libVLC",
        "FFmpeg",
        "python-vlc",
        "curl_cffi",
        "PyInstaller",
    ):
        assert component in notices


def test_source_offer_has_contact_and_sources():
    offer = (ROOT / "SOURCE_OFFER.md").read_text()
    assert "issues" in offer
    assert "videolan.org" in offer
    assert "ffmpeg.org" in offer


def test_build_collects_and_validates_notices():
    build_script = (ROOT / "packaging" / "build-appimage.sh").read_text()
    workflow = (ROOT / ".github" / "workflows" / "appimage-build.yml").read_text()
    assert "collect-licenses.py" in build_script
    assert "validate_license_notices" in build_script
    assert "THIRD_PARTY_NOTICES.md" in workflow
    assert "SOURCE_OFFER.md" in workflow


def test_help_menu_opens_packaged_notices(qtbot):
    from bandcamp_player.ui.main_window import MainWindow

    window = MainWindow()
    qtbot.addWidget(window)
    assert window.license_action.text() == "Third-Party Licenses"
    assert window.about_action.text() == "About Bandcamp Player"
    text = window._load_notice_text()
    assert "Third-Party Notices" in text
    assert "libVLC" in text
