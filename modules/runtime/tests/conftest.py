"""Actual module/runtime assembly. No import of either legacy application window."""
import importlib.abc
import sys
import time
import pytest


class NoLegacyWindow(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'app', 'shipping_app'}:
            raise AssertionError('Runtime assembly imported a legacy application window: ' + fullname)


def pytest_configure(config):
    sys.meta_path.insert(0, NoLegacyWindow())
    if config.getoption('markexpr') in ('ocr_module', 'shipping_module'):
        class NoMenu(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split('.')[0] == 'workdori_app':
                    raise AssertionError('Standalone module imported the menu application')
                if config.getoption('markexpr') == 'ocr_module' and fullname.split('.')[0] in {
                        'shipping_page', 'shipping_ui', 'shipping_store', 'uni_data'}:
                    raise AssertionError('Independent OCR imported shipping/storage: ' + fullname)
        sys.meta_path.insert(0, NoMenu())


@pytest.fixture(scope='session')
def qapp():
    from PySide6.QtWidgets import QApplication
    application = QApplication.instance() or QApplication([])
    application.setQuitOnLastWindowClosed(False)
    yield application
    # Test copies own QMimeData; release it while the QApplication is alive.
    # Native/offscreen shutdown is not a clipboard-content assertion boundary.
    application.clipboard().clear();application.processEvents()


def wait(application, predicate, timeout=40):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        application.processEvents()
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError('Module operation did not complete')


@pytest.fixture(scope='session')
def samples(tmp_path_factory):
    from smoke import create_fixtures
    root = tmp_path_factory.mktemp('synthetic-documents')
    create_fixtures(root)
    return root


@pytest.fixture
def assembled(qapp, tmp_path):
    from desktop_composition import DesktopComposition
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    compositions = []
    stores = []

    def create(mode='menu'):
        folder = tmp_path / str(len(compositions))
        folder.mkdir()
        store = None
        if mode != 'ocr':
            import _uni_data_library
            from uni_data.shipping_store import ShippingStore
            store = ShippingStore(folder / 'synthetic.db')
        if store is not None:
            stores.append(store)
        # No startup access until the user opens settings. Tests supply a fake backend below.
        class RunBackend:
            def __init__(self): self.value = None
            def read(self): return self.value
            def write(self, value): self.value = value
        composition = DesktopComposition(store=store, settings_store=HotkeySettings(folder / 'settings.ini'),
            startup_manager=WindowsStartup(backend=RunBackend()), mode=mode, enable_tray=False,
            journal_path=folder/'journal.sqlite3', calendar_path=folder/'calendar.sqlite3')
        compositions.append(composition)
        composition.start()
        if composition.backups is not None:
            wait(qapp, lambda: composition.backups.attempt_day is not None and not composition.backups.busy)
        return composition

    yield create
    for composition in compositions:
        for dialog in (composition.ocr.settings_dialog, composition.ocr.numeric_dialog, composition.ocr.region_dialog):
            if dialog is not None:
                dialog.reject()
        if composition.journal is not None:
            # Synthetic-fixture cleanup must also finish after a failed assertion.
            todo=composition.journal.todo;todo.new_text.clear()
            if todo.selected is not None:todo.edit_text.setText(todo.rows[todo.selected]['text'])
            composition.journal.entries.body.setPlainText(composition.journal.entries.original)
        composition.request_exit()
        wait(qapp, lambda: not composition.ocr.thread.isRunning())
        composition.close_journal()
        composition.close_calendar()
        composition.host.deleteLater()
        qapp.processEvents()
    for store in stores:
        store.close()


@pytest.fixture
def native_capture_environment(qapp,request):
    # A virtual offscreen QScreen is not a Windows monitor. Do not turn a
    # desktop API failure into a product failure or count this as a pass.
    request.node.user_properties.append(('qt_platform',qapp.platformName()))
    if sys.platform != 'win32' or qapp.platformName() != 'windows':
        pytest.skip('Native capture requires Windows Qt + desktop; run scripts/test-native-capture.ps1. Not verified in this suite.')
    request.node.user_properties.append(('actual_dpr',qapp.primaryScreen().devicePixelRatio()))
    return qapp
