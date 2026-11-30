import os
import shutil
import tempfile

# Headless Qt for widget tests (pytest-qt creates QApplication).
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Always isolate QSettings writes from the developer's real config.
_TEST_CONFIG_HOME = tempfile.mkdtemp(prefix="bandcamp-test-")
os.environ["XDG_CONFIG_HOME"] = _TEST_CONFIG_HOME


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TEST_CONFIG_HOME, ignore_errors=True)
