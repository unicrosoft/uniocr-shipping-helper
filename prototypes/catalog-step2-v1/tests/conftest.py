import importlib.abc
import sys
from pathlib import Path
import pytest


class Guard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','uni_data','app','shipping_store','desktop_composition','rapidocr','onnxruntime','openpyxl'}:
            raise AssertionError('UI preview imported a database, product module or engine: '+fullname)


def pytest_configure(config):
    allowed=Path(__file__).resolve().parent
    for value in config.args:
        path=(Path(config.invocation_params.dir)/value.split('::')[0]).resolve()
        if not path.is_relative_to(allowed):
            raise pytest.UsageError('시제품 검사 경로를 명시해 주세요: prototypes/catalog-step2-v1/tests. 제품/로컬 자료 폴더는 수집하지 않습니다.')
    sys.meta_path.insert(0,Guard())
    from catalog_preview import guard
    sys.addaudithook(guard)


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app
