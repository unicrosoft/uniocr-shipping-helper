import pytest
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication,QMainWindow

@pytest.fixture(scope='session')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    return app

@pytest.fixture
def store(tmp_path):
    from shipping_store import ShippingStore
    value=ShippingStore(tmp_path/'test.sqlite3')
    yield value
    value.close()

class Owner(QMainWindow):
    copy_status=Signal(str)
    def copy_text(self,text):
        self.copied=text

@pytest.fixture
def owner(qapp,tmp_path):
    from hotkey_settings import HotkeySettings
    value=Owner();value.settings_store=HotkeySettings(tmp_path/'settings.ini')
    value.resize(1200,850);value.show();qapp.processEvents()
    yield value
    value.close();value.deleteLater();qapp.processEvents()
