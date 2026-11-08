"""The library suite must never import the desktop application or OCR engines."""
import importlib.abc
import sys


class NoDesktopOrEngine(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'PySide6', 'shiboken6', 'app', 'shipping_app', 'shipping_ui',
            'request_document', 'request_classification', 'core',
            'rapidocr', 'onnxruntime', '_uni_data_library', '_uniocr_library',
        }:
            raise AssertionError('Forbidden library dependency: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, NoDesktopOrEngine())
