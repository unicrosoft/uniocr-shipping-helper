"""No real settings, Windows registration, backup service or database in UI tests."""
import importlib.abc
import sys
import pytest

class FeatureGuard(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'sqlite3','winreg','workdori_app','desktop_composition','shipping_store','ocr_runtime','ocr_page','request_review',
            'work_calendar','work_journal','workspace_backup','daily_backup','backup_restore','backup_ui','hotkey_settings','windows_startup',
            'workdori_ui','workdori_ui_v14','closing_ui','pallet_ui','reference_ui','calendar_ui','journal_ui','ocr_preview_ui','rapidocr','onnxruntime'}:
            raise AssertionError('Settings preview imported a runtime feature: '+fullname)

def pytest_configure(config):
    sys.meta_path.insert(0,FeatureGuard())
    def audit(event,args):
        if event in ('sqlite3.connect','socket.connect') or event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
            raise AssertionError('No DB/network/registry write in UI tests')
    sys.addaudithook(audit)

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app

@pytest.fixture
def page(qapp):
    from settings_preview_ui import SettingsPreviewWorkspace
    from fixtures import synthetic_values
    view=SettingsPreviewWorkspace(synthetic_values());view.resize(1920,1009);view.show();qapp.processEvents()
    yield view
    if view.dialog is not None:view.dialog.done(0)
    view.hide();view.deleteLater();qapp.processEvents()
