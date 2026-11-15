import pytest

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    return app

@pytest.fixture
def store(tmp_path):
    from shipping_store import ShippingStore
    value=ShippingStore(tmp_path/'test.db')
    yield value
    value.close()

@pytest.fixture
def workspace(store,tmp_path,qapp):
    from shipping_ui import ShippingWorkspace
    from shipping_sort_settings import SortSettings
    from datetime import datetime
    from PySide6.QtCore import QDate
    w=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'test.ini'),clock=lambda:datetime(2034,6,21,10))
    w.day.setDate(QDate(2034,6,21));w.resize(1000,850);w.show();qapp.processEvents()
    from PySide6.QtTest import QTest
    w.activateWindow();assert QTest.qWaitForWindowActive(w,3000)
    yield w
    w.dispatch_timer.stop();w.close();w.deleteLater();qapp.processEvents()
