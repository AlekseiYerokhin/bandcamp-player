import os
from pathlib import Path

from PySide6.QtCore import QSettings


def test_settings_use_test_config_home():
    config_home = Path(os.environ["XDG_CONFIG_HOME"])
    assert config_home.name.startswith("bandcamp-test-")
    assert str(QSettings().fileName()).startswith(str(config_home))
