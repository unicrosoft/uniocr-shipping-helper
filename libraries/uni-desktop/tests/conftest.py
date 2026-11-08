import importlib.abc
import sys
import pytest


class NoFeatures(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app','ocr_runtime','shipping_app','shipping_store','workdori_app',
                                     'uniocr','uni_data','rapidocr','onnxruntime','sqlite3'}:
            raise AssertionError('Desktop adapter imported a feature: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, NoFeatures())


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])
