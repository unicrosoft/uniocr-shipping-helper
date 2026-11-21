import importlib.abc
import sys
import time
import pytest


class IndependentProof(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split('.')[0] in {'app','shipping_app','workdori_app'}:
            raise AssertionError('Proof module imported a whole application: '+fullname)


def pytest_configure(config):
    sys.meta_path.insert(0,IndependentProof())


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    application=QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    yield application
    # Release the suite's synthetic QMimeData while Qt and Python are alive.
    # Clipboard assertions happen inside tests, before this teardown boundary.
    application.clipboard().clear();application.processEvents()


def wait(qapp,predicate,timeout=40):
    until=time.monotonic()+timeout
    while time.monotonic()<until:
        qapp.processEvents()
        if predicate():return
        time.sleep(.01)
    raise AssertionError('Proof module operation did not finish')


@pytest.fixture
def store(tmp_path):
    from shipping_store import ShippingStore
    value=ShippingStore(tmp_path/'synthetic-proof.db')
    yield value
    value.close()
