"""Stage 2 shell verification never starts feature controllers or databases."""
import importlib.abc
import sys
import pytest

class ShellImportGuard(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sqlite3', 'shipping_store', 'shipping_page', 'ocr_runtime', 'desktop_composition', 'work_journal', 'work_calendar', 'workspace_backup', 'rapidocr', 'onnxruntime'}:
            raise AssertionError('Shell-only test imported a feature: ' + fullname)

def pytest_configure(config):
    sys.meta_path.insert(0, ShellImportGuard())

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app
