"""Synthetic shipping only; explicit repositories and preference locations."""
import importlib.abc
import sys
import pytest

class NoOtherModule(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'app','shipping_app','workdori_app','desktop_composition','ocr_runtime','work_calendar','work_journal','rapidocr','onnxruntime'}:
            raise AssertionError('Shipping-only UI test imported another runtime: '+fullname)

def pytest_configure(config):sys.meta_path.insert(0,NoOtherModule())

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    return app

@pytest.fixture
def env(qapp,tmp_path,monkeypatch):
    from PySide6.QtCore import QDate
    from PySide6.QtWidgets import QMainWindow
    from hotkey_settings import HotkeySettings
    from dispatch_rule_settings import RuleSettings
    from shipping_store import ShippingStore
    from shipping_sort_settings import SortSettings
    from shipping_ui import ShippingWorkspace
    from datetime import datetime
    initialize=RuleSettings.__init__
    monkeypatch.setattr(RuleSettings,'__init__',lambda self,path=None:initialize(self,tmp_path/'settings.ini' if path is None else path))
    owner=QMainWindow();owner.settings_store=HotkeySettings(tmp_path/'settings.ini')
    store=ShippingStore(tmp_path/'shipping-test.sqlite3')
    w=ShippingWorkspace(store,owner,sort_settings=SortSettings(tmp_path/'settings.ini'),clock=lambda:datetime(2034,6,21,10))
    owner.setCentralWidget(w);owner.resize(1920,1009);owner.show();w.day.setDate(QDate(2034,6,21));qapp.processEvents()
    yield owner,w,store
    w.dispatch_timer.stop();owner.close();owner.deleteLater();qapp.processEvents();store.close()
