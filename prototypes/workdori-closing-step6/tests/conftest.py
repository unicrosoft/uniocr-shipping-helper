"""Only closing UI and shared design: no product, printing, DB or network."""
import importlib.abc
import sys
import pytest

class FeatureGuard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','workdori_app','desktop_composition','shipping_store','shipping_page','ocr_runtime',
            'work_calendar','work_journal','workspace_backup','workdori_ui','workdori_ui_v14','workdori_prompt_compact','pallet_ui','reference_ui','rapidocr','onnxruntime'} or fullname=='PySide6.QtPrintSupport':
            raise AssertionError('Closing UI imported another feature or printing: '+fullname)

def pytest_configure(config):
    sys.meta_path.insert(0,FeatureGuard())
    def audit(event,args):
        if event in ('sqlite3.connect','socket.connect'):raise AssertionError('No DB/network in closing UI tests')
    sys.addaudithook(audit)

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app

@pytest.fixture
def page(qapp):
    from closing_ui import ClosingWorkspace
    from fixtures import MemoryClosingPorts
    ports=MemoryClosingPorts();view=ClosingWorkspace(ports);view.resize(1920,1009);view.show();qapp.processEvents()
    yield view,ports
    if view.dialog is not None:view.dialog.done(0)
    view.hide();view.deleteLater();qapp.processEvents()
