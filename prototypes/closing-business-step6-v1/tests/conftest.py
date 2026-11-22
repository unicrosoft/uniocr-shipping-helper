import importlib.abc
from pathlib import Path
import sys
import pytest


class NoProduct(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','uni_data','shipping_store','desktop_composition','onnxruntime','rapidocr','work_calendar','work_journal'} or fullname=='PySide6.QtPrintSupport':
            raise AssertionError('Proposal cannot import product/DB/engine/printing: '+fullname)


def pytest_configure(config):
    allowed=Path(__file__).resolve().parent
    for arg in config.args:
        if not (Path(config.invocation_params.dir)/arg.split('::')[0]).resolve().is_relative_to(allowed):
            raise pytest.UsageError('Only select this proposal test folder')
    sys.meta_path.insert(0,NoProduct())
    from preview import guard
    sys.addaudithook(guard)


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture
def page(qapp):
    from preview import Workspace
    w=Workspace();w.show();qapp.processEvents()
    # Windows adjusts the initial frame to its available work area. Measure
    # the explicit client reference size after that first native show event.
    w.resize(1920,1080);qapp.processEvents()
    yield w
    w.close();w.deleteLater();qapp.processEvents()
