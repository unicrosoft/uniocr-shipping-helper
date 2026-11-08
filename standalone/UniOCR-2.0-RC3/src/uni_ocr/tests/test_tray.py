import threading
from pathlib import Path
import sys
import pytest
from PIL import Image
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QSystemTrayIcon
sys.path.insert(0,str(Path(__file__).parents[1]))
from app import MainWindow
from tray_controller import application_icon
from hotkey_settings import HotkeySettings
from screen_capture import GlobalCaptureHotkey
from test_app import qapp,pump,samples


def exit_window(window,qapp):
    window.request_exit()
    pump(qapp,lambda:not window.thread.isRunning() and (window.tray.icon is None or not window.tray.icon.isVisible()))


def test_icon_has_native_sizes_and_transparency(qapp):
    icon=application_icon()
    assert not icon.isNull()
    sizes={(s.width(),s.height()) for s in icon.availableSizes()}
    assert {(16,16),(20,20),(24,24),(32,32),(48,48),(256,256)}<=sizes
    image=icon.pixmap(32,32).toImage()
    assert image.hasAlphaChannel() and image.pixelColor(0,0).alpha()==0
    assert image.pixelColor(16,16).alpha()==255


def test_close_reopen_double_click_preserves_work(qapp,samples):
    window=MainWindow(enable_tray=True)
    window.show()
    try:
        assert window.tray.available and window.tray.icon.isVisible()
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        previous=(window.path,window.current_page,window.page_count,tuple(window.view.words),set(window.view.selected),window.view.transform(),window.worker.document,window.worker.ocr)
        for reopen in ['menu','double-click','menu']:
            window.close()
            assert not window.isVisible() and not window.closing
            assert window.capture_hotkey.registered and window.thread.isRunning()
            assert not qapp.quitOnLastWindowClosed()
            if reopen=='menu':
                window.tray.open_action.trigger()
            else:
                window.tray.activated(QSystemTrayIcon.ActivationReason.DoubleClick)
            assert window.isVisible()
            assert previous==(window.path,window.current_page,window.page_count,tuple(window.view.words),set(window.view.selected),window.view.transform(),window.worker.document,window.worker.ocr)
        window.tray.quit_action.trigger()
        pump(qapp,lambda:not window.thread.isRunning() and (window.tray.icon is None or not window.tray.icon.isVisible()))
        assert not window.capture_hotkey.registered and not window.tray.icon.isVisible()
        available=GlobalCaptureHotkey(lambda:None)
        assert available.registered
        available.close()
    finally:
        exit_window(window,qapp)


def test_minimized_tray_reopen_and_hidden_capture_cancel(qapp):
    window=MainWindow(enable_tray=True)
    window.showMinimized()
    try:
        window.close()
        window.tray.open_action.trigger()
        assert window.isVisible() and not window.isMinimized()
        window.close()
        window.begin_capture()
        assert window.capture_session is not None
        window.capture_session.finish(None,'취소')
        assert window.isVisible() and window.capture_hotkey.registered
    finally:
        exit_window(window,qapp)


def test_close_during_ocr_keeps_job_running_and_result_available(qapp,samples):
    window=MainWindow(enable_tray=True)
    window.show()
    release=threading.Event()
    started=threading.Event()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        class PausedOCR:
            def recognize(self,image,enhance=False):
                started.set()
                if not release.wait(10):
                    raise TimeoutError('test release missing')
                return []
        window.worker.ocr=PausedOCR()
        window.start(None,0,image=Image.new('RGB',(100,80),'white'))
        pump(qapp,started.is_set)
        window.close()
        assert not window.isVisible() and window.busy and not window.worker.cancelled.is_set()
        assert window.capture_hotkey.registered
        release.set()
        pump(qapp,lambda:not window.busy)
        assert not window.isVisible() and window.worker.source_image.size==(100,80)
        window.worker.ocr=engine
        window.tray.open_action.trigger()
        assert window.isVisible() and window.page_count==1
    finally:
        release.set()
        exit_window(window,qapp)


def test_full_exit_during_ocr_waits_safely_and_discards_candidate(qapp,samples):
    window=MainWindow(enable_tray=True)
    release=threading.Event()
    started=threading.Event()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        previous=window.worker.document
        class PausedOCR:
            def recognize(self,image,enhance=False):
                started.set()
                release.wait(10)
                return []
        window.worker.ocr=PausedOCR()
        window.start(None,0,image=Image.new('RGB',(100,80),'white'))
        pump(qapp,started.is_set)
        window.tray.quit_action.trigger()
        assert window.closing and window.worker.cancelled.is_set() and not window.capture_hotkey.registered
        assert window.thread.isRunning() and window.worker.document is previous
        assert not window.tray.quit_action.isEnabled()
        window.request_exit()  # Repeated requests never interrupt or kill the thread.
        release.set()
        pump(qapp,lambda:not window.thread.isRunning() and (window.tray.icon is None or not window.tray.icon.isVisible()))
        assert not window.tray.icon.isVisible() and window.worker.document is previous
    finally:
        release.set()
        exit_window(window,qapp)


def test_full_exit_during_pending_capture(qapp):
    window=MainWindow(enable_tray=True)
    try:
        window.begin_capture()
        session=window.capture_session
        window.tray.quit_action.trigger()
        pump(qapp,lambda:not window.thread.isRunning() and (window.tray.icon is None or not window.tray.icon.isVisible()))
        assert session.finished and not window.isVisible()
        assert not window.capture_hotkey.registered and not window.tray.icon.isVisible()
    finally:
        exit_window(window,qapp)


def test_close_cancels_unsaved_settings_without_changing_shortcut(qapp,tmp_path):
    store=HotkeySettings(tmp_path/'settings.ini')
    window=MainWindow(store,enable_tray=True)
    window.show()
    try:
        window.open_settings()
        from PySide6.QtGui import QKeySequence
        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F4'))
        window.close()
        assert window.settings_dialog is None and not window.isVisible()
        assert store.load()[0]=='Ctrl+F2' and window.capture_hotkey.registered
    finally:
        exit_window(window,qapp)


def test_no_tray_availability_closes_normally(qapp,monkeypatch):
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:False))
    window=MainWindow(enable_tray=True)
    window.show()
    assert not window.tray.available
    window.close()
    pump(qapp,lambda:not window.thread.isRunning() and not window.isVisible() and (window.tray.icon is None or not window.tray.icon.isVisible()))
    assert not window.isVisible() and not window.capture_hotkey.registered


def test_standalone_real_event_loop_tray_and_native_capture(qapp,tmp_path):
    from tray_verification import tray_checks
    window=MainWindow(enable_tray=False)
    try:
        checks=[]
        def check(condition,name):
            assert condition,name
            checks.append(name)
        result=tray_checks(window,qapp,lambda predicate:pump(qapp,predicate,timeout=45),check,tmp_path)
        assert result['passed'] and len(checks)>=40
    finally:
        exit_window(window,qapp)

def test_windows_session_close_does_not_hide_to_tray(qapp,monkeypatch):
    window=MainWindow(enable_tray=True)
    window.show()
    monkeypatch.setattr(qapp,'isSavingSession',lambda:True)
    window.close()
    pump(qapp,lambda:not window.thread.isRunning() and not window.tray.icon.isVisible())
    assert window.closing and not window.capture_hotkey.registered

def test_background_region_review_is_deferred_and_original_preserved(qapp,samples):
    from core import Word
    from region import RegionResult
    window=MainWindow(enable_tray=True)
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        previous=tuple(window.view.words)
        candidate=Word('검토',((20,20),(80,20),(80,60),(20,60)),0,0,.95)
        window.close()
        # Controlled worker result: no automatic application or unsolicited dialog.
        window.region_loaded(RegionResult((10,10,100,80),(candidate,),frozenset()))
        assert not window.isVisible() and not window.region_dialog.isVisible()
        assert tuple(window.view.words)==previous
        window.begin_capture()
        assert window.isVisible() and window.region_dialog.isVisible()
        assert window.capture_session is None and tuple(window.view.words)==previous
        window.region_dialog.reject()
        assert window.region_dialog is None and tuple(window.view.words)==previous
    finally:
        exit_window(window,qapp)
