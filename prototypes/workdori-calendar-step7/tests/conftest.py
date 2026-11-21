"""No real calendar store, product runtime, other prototype, database or network."""
import importlib.abc
import sys
import pytest

class FeatureGuard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','workdori_app','desktop_composition','shipping_store','shipping_page','ocr_runtime',
            'work_calendar','work_journal','workspace_backup','workdori_ui','workdori_ui_v14','workdori_prompt_compact','closing_ui','pallet_ui','reference_ui','rapidocr','onnxruntime'}:
            raise AssertionError('Calendar prototype imported another feature: '+fullname)

def pytest_configure(config):
    sys.meta_path.insert(0,FeatureGuard())
    def audit(event,args):
        if event in ('sqlite3.connect','socket.connect'):raise AssertionError('No DB/network in UI tests')
    sys.addaudithook(audit)

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app

@pytest.fixture
def page(qapp):
    from calendar_ui import CalendarWorkspace
    from memory_demo import MemoryCalendarPorts
    ports=MemoryCalendarPorts();view=CalendarWorkspace(ports);view.resize(1920,1009);view.show();qapp.processEvents()
    yield view,ports
    if view.editor is not None:
        if view.editor.guard is not None:view.editor.guard.done(0)
        view.editor.initial_title=view.editor.title_input.text();view.editor.initial_body=view.editor.body_input.toPlainText();view.editor.reject()
    if view.dialog is not None:view.dialog.done(0)
    view.hide();view.deleteLater();qapp.processEvents()
