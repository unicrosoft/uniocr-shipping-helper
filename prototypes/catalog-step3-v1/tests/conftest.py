import importlib.abc
import sys
from pathlib import Path
import pytest


class NoProduct(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','uni_data','shipping_store','app','desktop_composition','rapidocr','onnxruntime','openpyxl'}:
            raise AssertionError('Design cannot import product/DB/engine: '+fullname)


def pytest_configure(config):
    allowed=Path(__file__).resolve().parent
    for arg in config.args:
        if not (Path(config.invocation_params.dir)/arg.split('::')[0]).resolve().is_relative_to(allowed):
            raise pytest.UsageError('Explicitly select prototypes/catalog-step3-v1/tests only')
    sys.meta_path.insert(0,NoProduct())
    from preview import guard
    sys.addaudithook(guard)


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app
