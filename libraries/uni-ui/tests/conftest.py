"""Independent UI tests must not import a menu app, a feature, or a database."""
import importlib.abc
import sys
import pytest


class FeatureImportGuard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {
            'app', 'shipping_app', 'shipping_ui', 'shipping_store', 'workdori_app',
            'uniocr', 'uni_data', 'rapidocr', 'onnxruntime', 'sqlite3',
            'workdori_ui', 'workdori_ui_v14', 'workdori_prompt_compact',
            'work_journal', 'work_calendar',
        }:
            raise AssertionError('Shared UI depends on feature: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, FeatureImportGuard())


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app
