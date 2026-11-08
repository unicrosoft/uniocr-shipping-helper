"""Pages must be usable without the legacy combined window or a menu application."""
import importlib.abc
import sys
import pytest


class NoApplicationWindow(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app', 'shipping_app', 'workdori_app', 'rapidocr', 'onnxruntime'}:
            raise AssertionError('Page imported an application/engine: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, NoApplicationWindow())


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app
