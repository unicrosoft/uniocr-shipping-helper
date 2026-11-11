import time
import pytest

@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    return app

def wait(app,predicate,seconds=30):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        app.processEvents()
        if predicate():return
        time.sleep(.01)
    raise AssertionError('Backup operation timed out')

@pytest.fixture
def store(tmp_path):
    from shipping_store import ShippingStore
    value=ShippingStore(tmp_path/'synthetic.db')
    yield value
    value.close()
