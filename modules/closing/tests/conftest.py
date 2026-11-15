import pytest


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture
def seeded(tmp_path):
    from shipping_store import ShippingStore
    from closing_probe import seed
    store=ShippingStore(tmp_path/'synthetic.sqlite3');values=seed(store)
    yield store,values
    store.close()
