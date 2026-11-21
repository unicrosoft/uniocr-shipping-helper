import threading
import time
import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
from conftest import wait


def editor(module):
    from shipping_store import Shipment
    from shipping_ui import ShipmentEditor
    saved = module.store.save(Shipment(customer='보존할 합성 거래처', shipping_company='jiwoo'))
    dialog = ShipmentEditor(module.store, saved, module.shipping.workspace)
    module.shipping.workspace.editor = dialog
    dialog.open()
    dialog.inputs['customer'].setText('미저장 합성 입력')
    return saved, dialog


def answer(parent, button, observations):
    timer = QTimer(parent)
    timer.setInterval(10)
    def click():
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, QMessageBox) and dialog.button(button) is not None:
            observations.append(dialog.windowTitle())
            QTest.mouseClick(dialog.button(button), Qt.MouseButton.LeftButton)
    timer.timeout.connect(click)
    timer.start()
    return timer


@pytest.mark.menu_integration
def test_discard_approval_is_requested_once_across_async_shutdown(qapp, assembled):
    module = assembled()
    saved, dialog = editor(module)
    asked = []
    timer = answer(module.host, QMessageBox.StandardButton.Discard, asked)
    try:
        module.request_exit()
        wait(qapp, lambda: not module.ocr.thread.isRunning())
        qapp.processEvents()
        assert len(asked) == 1
        assert module.store.get(saved.id).customer == '보존할 합성 거래처'
    finally:
        timer.stop()
        module.shipping.workspace.editor = None
        dialog.deleteLater()


@pytest.mark.menu_integration
def test_session_save_close_respects_real_editor_cancel(qapp, assembled, monkeypatch):
    module = assembled()
    saved, dialog = editor(module)
    asked = []
    timer = answer(module.host, QMessageBox.StandardButton.Cancel, asked)
    available = module.ocr.tray.available
    module.ocr.tray.available = True
    try:
        with monkeypatch.context() as patch:
            patch.setattr(QApplication, 'isSavingSession', lambda *args: True)
            assert not module.host.close()
        assert len(asked) == 1 and dialog.isVisible()
        assert module.ocr.thread.isRunning() and not module.ocr.exit_requested
        assert module.store.get(saved.id).customer == '보존할 합성 거래처'
    finally:
        timer.stop()
        module.ocr.tray.available = available
        dialog.inputs['customer'].setText('보존할 합성 거래처')
        dialog.reject()
        module.shipping.workspace.editor = None
        dialog.deleteLater()


@pytest.mark.menu_integration
def test_exit_during_request_ocr_uses_ordinary_cancel_before_closing(qapp, assembled, monkeypatch):
    import request_review
    from request_document import RequestError
    module = assembled()
    started = threading.Event()
    def paused(inputs, *, cancelled, progress):
        started.set()
        until = time.monotonic()+10
        while not cancelled() and time.monotonic() < until:
            time.sleep(.005)
        assert cancelled(), 'Cancellation was not delivered'
        raise RequestError('합성 인식 취소')
    monkeypatch.setattr(request_review, 'build_packet', paused)
    timer = QTimer(module.host)
    timer.setInterval(10)
    requested = []
    def close():
        if started.is_set() and not requested:
            requested.append(True)
            module.request_exit()
            assert not module.ocr.exit_requested
    timer.timeout.connect(close)
    timer.start()
    try:
        module.shipping.import_requests(())
        wait(qapp, lambda: not module.ocr.thread.isRunning())
        assert requested and module.ocr.exit_requested
        assert module.store.list() == []
    finally:
        timer.stop()


@pytest.mark.menu_integration
def test_menu_factory_failure_keeps_real_ocr_and_retries_shipping(qapp, tmp_path, samples, monkeypatch):
    from desktop_composition import DesktopComposition
    import shipping_page
    from shipping_store import ShippingStore
    from hotkey_settings import HotkeySettings
    store = ShippingStore(tmp_path / 'synthetic.db')
    real = shipping_page.ShippingPage
    attempts = []
    def fail_once(*args, **kwargs):
        attempts.append(True)
        if len(attempts) == 1:
            raise MemoryError('controlled first page failure')
        return real(*args, **kwargs)
    monkeypatch.setattr(shipping_page, 'ShippingPage', fail_once)
    module = DesktopComposition(store=store, settings_store=HotkeySettings(tmp_path / 'settings.ini'), enable_tray=False)
    module.start()
    try:
        assert module.host.menu.current_key is None and module.host.menu.error.isVisible()
        assert module.host.menu.select('ocr')
        module.ocr.start(str(samples / 'sample.png'), 0)
        wait(qapp, lambda: not module.ocr.busy)
        words = tuple(module.ocr.view.words)
        assert words and module.host.menu.select('shipping')
        assert len(attempts) == 2 and store.list() == []
        assert module.host.menu.select('ocr') and tuple(module.ocr.view.words) == words
    finally:
        module.request_exit()
        wait(qapp, lambda: not module.ocr.thread.isRunning())
        module.host.deleteLater()
        store.close()


@pytest.mark.menu_integration
def test_shared_font_property_respects_explicit_shipping_design(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys
    source = Path(__file__).resolve().parents[3] / 'src/uni_ocr'
    code = r'''
from dataclasses import replace
from pathlib import Path
import sys,time
import _uni_ui_library
import uni_ui.theme as theme
theme.DEFAULT_THEME=replace(theme.DEFAULT_THEME,font_family='Arial')
from PySide6.QtWidgets import QApplication,QListWidget
from desktop_composition import DesktopComposition
from hotkey_settings import HotkeySettings
from shipping_store import ShippingStore
application=QApplication([]);application.setQuitOnLastWindowClosed(False)
folder=Path(sys.argv[1]);store=ShippingStore(folder/'synthetic.db')
module=DesktopComposition(store=store,settings_store=HotkeySettings(folder/'settings.ini'),enable_tray=False)
try:
    assert module.host.font().family()=='Arial'
    assert module.ocr.tray.font_family=='Arial'
    assert 'Arial' in module.ocr.ocr_page.styleSheet()
    assert all(widget.font().family()=='Pretendard' for widget in module.shipping.workspace.findChildren(QListWidget))
    assert module.shipping.workspace.property('shippingDesignEnabled')
finally:
    module.request_exit()
    until=time.monotonic()+5
    while module.ocr.thread.isRunning() and time.monotonic()<until:
        application.processEvents();time.sleep(.01)
    assert not module.ocr.thread.isRunning()
    store.close()
'''
    environment = dict(os.environ, PYTHONPATH=str(source), QT_QPA_PLATFORM='offscreen')
    completed = subprocess.run([sys.executable, '-c', code, str(tmp_path)],
        capture_output=True, text=True, env=environment, timeout=20)
    assert completed.returncode == 0, completed.stdout + completed.stderr
