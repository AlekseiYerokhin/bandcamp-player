import re
from pathlib import Path

ROOT = Path(__file__).parent.parent


def test_package_version_matches_changelog():
    pyproject = (ROOT / "pyproject.toml").read_text()
    version = re.search(r'^version = "([^"]+)"', pyproject, re.MULTILINE).group(1)
    changelog = (ROOT / "CHANGELOG.md").read_text()
    assert f"## [{version}]" in changelog


def test_package_assets_exist():
    assets = ROOT / "bandcamp_player" / "assets"
    assert (assets / "icon.png").is_file()
    assert (assets / "icon32.png").is_file()
