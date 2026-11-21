"""UI-only checks: no production OCR, other modules, DB, model or network."""
import importlib.abc
import sys
import pytest

class FeatureGuard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','workdori_app','desktop_composition','shipping_store','shipping_page','ocr_runtime','ocr_page',
            'request_review','request_document','request_storage','work_calendar','work_journal','workspace_backup','workdori_ui','workdori_ui_v14',
            'workdori_prompt_compact','closing_ui','pallet_ui','reference_ui','calendar_ui','journal_ui','rapidocr','onnxruntime','paddle','paddleocr'}:
            raise AssertionError('OCR preview imported a runtime feature: '+fullname)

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
    from ocr_preview_ui import OcrPreviewWorkspace
    from fixtures import synthetic_content
    view=OcrPreviewWorkspace(synthetic_content());view.resize(1920,1009);view.show();qapp.processEvents()
    yield view
    view.hide();view.deleteLater();qapp.processEvents()
