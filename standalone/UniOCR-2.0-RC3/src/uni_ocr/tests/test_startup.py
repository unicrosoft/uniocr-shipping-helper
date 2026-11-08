import sys
from pathlib import Path
import time
import winreg
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QSystemTrayIcon
sys.path.insert(0,str(Path(__file__).parents[1]))
from app import MainWindow
from hotkey_settings import HotkeySettings,SettingsError
from startup_verification import MemoryRunValue
from windows_startup import (WindowsStartup,WindowsRunValue,RunValue,StartupError,
                             STARTUP_FLAG,RUN_KEY,command_arguments)
from test_app import qapp,pump


@pytest.fixture
def manager(tmp_path):
    exe=tmp_path/'한글 공백 폴더'/'UniOCR.exe'
    exe.parent.mkdir()
    exe.write_bytes(b'synthetic executable path; never executed')
    return WindowsStartup(exe,MemoryRunValue())


def close(window,qapp):
    window.request_exit()
    pump(qapp,lambda:not window.thread.isRunning() and (window.tray.icon is None or not window.tray.icon.isVisible()))


def test_startup_defaults_off_and_quoted_unicode_path(manager):
    state=manager.load()
    assert not state.enabled and state.value is None
    change=manager.apply(True,state)
    value=manager.backend.read()
    assert value.data.startswith('"') and value.kind==winreg.REG_SZ
    assert command_arguments(value.data)==[str(manager.executable),STARTUP_FLAG]
    assert manager.load().enabled
    assert manager.apply(True,manager.load()) is None
    manager.rollback(change)
    assert manager.backend.read() is None


def test_disable_and_rollback_preserve_previous_release_path(manager,tmp_path):
    old=tmp_path/'old'/'UniOCR.exe'
    manager.backend.value=RunValue(f'"{old}" {STARTUP_FLAG}',winreg.REG_SZ)
    state=manager.load()
    change=manager.apply(True,state)
    assert command_arguments(manager.backend.read().data)[0]==str(manager.executable)
    manager.rollback(change)
    assert manager.backend.read()==state.value
    removed=manager.apply(False,state)
    assert not manager.load().enabled
    manager.rollback(removed)
    assert manager.backend.read()==state.value


@pytest.mark.parametrize('value',[
    RunValue('some other application',winreg.REG_SZ),
    RunValue('"C:\\other.exe" --other-flag',winreg.REG_SZ),
    RunValue('"C:\\other.exe" '+STARTUP_FLAG+' extra',winreg.REG_SZ),
    RunValue('%USERPROFILE%\\UniOCR.exe '+STARTUP_FLAG,winreg.REG_EXPAND_SZ),
    RunValue('UniOCR.exe '+STARTUP_FLAG,winreg.REG_SZ),
    RunValue(['other'],winreg.REG_MULTI_SZ)])
def test_foreign_or_malformed_entry_is_not_modified(manager,value):
    manager.backend.value=value
    with pytest.raises(StartupError):
        manager.load()
    assert manager.backend.read()==value


def test_external_change_is_not_overwritten_or_rolled_back(manager):
    before=manager.load()
    manager.backend.value=RunValue('foreign',winreg.REG_SZ)
    with pytest.raises(StartupError):
        manager.apply(True,before)
    assert manager.backend.value.data=='foreign'
    manager.backend.value=None
    change=manager.apply(True,manager.load())
    manager.backend.value=RunValue('externally changed',winreg.REG_SZ)
    with pytest.raises(StartupError):
        manager.rollback(change)
    assert manager.backend.value.data=='externally changed'


def test_missing_or_unavailable_executable_and_windows_limit(manager):
    manager.executable=manager.executable.with_name('missing.exe')
    with pytest.raises(StartupError):
        manager.apply(True,manager.load())
    developer=WindowsStartup(None,MemoryRunValue())
    assert not developer.can_enable and not developer.load().enabled
    with pytest.raises(StartupError):
        developer.desired_value()
    # Long existing path made of short components: enforce the documented Run limit.
    folder=manager.executable.parent
    for index in range(5):
        folder=folder/('segment'+str(index)+'x'*25)
    folder.mkdir(parents=True)
    exe=folder/'UniOCR.exe'
    exe.write_bytes(b'fixture')
    with pytest.raises(StartupError,match='너무 깁니다'):
        WindowsStartup(exe,MemoryRunValue()).desired_value()


def test_gui_cancel_enable_disable_and_reopen(qapp,tmp_path,manager):
    window=MainWindow(HotkeySettings(tmp_path/'settings.ini'),startup_manager=manager)
    window.show()
    try:
        window.open_settings()
        assert not window.startup_checkbox.isChecked()
        window.startup_checkbox.setChecked(True)
        window.settings_dialog.reject()
        assert not manager.load().enabled
        window.open_settings()
        window.startup_checkbox.setChecked(True)
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is None and manager.load().enabled
        window.open_settings()
        assert window.startup_checkbox.isChecked()
        window.startup_checkbox.setChecked(False)
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert not manager.load().enabled and window.capture_hotkey.registered
    finally:
        close(window,qapp)


def test_registry_write_failure_keeps_shortcut_and_preference(qapp,tmp_path,manager):
    class Denied(MemoryRunValue):
        def write(self,value):
            raise StartupError('변경하지 못했습니다')
    manager.backend=Denied()
    store=HotkeySettings(tmp_path/'settings.ini')
    window=MainWindow(store,startup_manager=manager)
    try:
        old=window.capture_hotkey
        window.open_settings()
        window.startup_checkbox.setChecked(True)
        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F6'))
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None and '변경하지 못했습니다' in window.shortcut_notice.text()
        assert window.capture_hotkey is old and old.registered and not store.path.exists()
    finally:
        close(window,qapp)


@pytest.mark.parametrize('previously_enabled',[False,True])
def test_settings_file_failure_rolls_back_startup_registration(qapp,tmp_path,manager,previously_enabled):
    if previously_enabled:
        manager.apply(True,manager.load())
    original=manager.backend.read()
    class Failed(HotkeySettings):
        def save(self,sequence):
            raise SettingsError('controlled save failure')
    window=MainWindow(Failed(tmp_path/'settings.ini'),startup_manager=manager)
    try:
        old=window.capture_hotkey
        window.open_settings()
        window.startup_checkbox.setChecked(not previously_enabled)
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None and manager.backend.read()==original
        assert window.capture_hotkey is old and old.registered
    finally:
        close(window,qapp)


def test_rollback_failure_is_reported_without_claiming_success(qapp,tmp_path,manager):
    class FailedRollback(MemoryRunValue):
        def write(self,value):
            if value is None and self.value is not None:
                raise StartupError('rollback denied')
            self.value=value
    manager.backend=FailedRollback()
    class Failed(HotkeySettings):
        def save(self,sequence):
            raise SettingsError('controlled save failure')
    window=MainWindow(Failed(tmp_path/'settings.ini'),startup_manager=manager)
    try:
        window.open_settings()
        window.startup_checkbox.setChecked(True)
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None and '되돌리지 못했습니다' in window.shortcut_notice.text()
        assert manager.load().enabled and window.capture_sequence=='Ctrl+F2'
    finally:
        close(window,qapp)


def test_foreign_entry_disables_only_startup_setting(qapp,tmp_path,manager):
    manager.backend.value=RunValue('foreign application',winreg.REG_SZ)
    window=MainWindow(HotkeySettings(tmp_path/'settings.ini'),startup_manager=manager)
    try:
        window.open_settings()
        assert not window.startup_checkbox.isEnabled()
        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F6'))
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.capture_sequence=='Ctrl+Shift+F6' and manager.backend.value.data=='foreign application'
    finally:
        close(window,qapp)


def test_startup_falls_back_to_visible_window_without_tray(qapp,monkeypatch,manager):
    monkeypatch.setattr(QSystemTrayIcon,'isSystemTrayAvailable',staticmethod(lambda:False))
    window=MainWindow(enable_tray=True,startup_manager=manager)
    try:
        window.start_application(startup=True)
        assert window.isVisible() and not window.tray.available
    finally:
        close(window,qapp)


def test_controlled_notice_once_per_run_five_seconds_and_exit_cleanup(qapp,manager):
    window=MainWindow(enable_tray=True,startup_manager=manager)
    try:
        window.start_application(startup=True)
        assert not window.isVisible() and window.tray.notice_shown
        notice=window.tray.notice
        assert notice is not None and notice.isVisible() and notice.timer.interval()==5000
        window.tray.notify_background()
        assert window.tray.notice is notice
        started=time.monotonic()
        pump(qapp,lambda:window.tray.notice is None,timeout=8)
        assert 4.8<=time.monotonic()-started<8
        window.reopen_window()
        window.close()
        assert window.tray.notice is None
    finally:
        close(window,qapp)
    # A different run gets its own one-time notification; quit cancels its timer.
    other=MainWindow(enable_tray=True,startup_manager=manager)
    other.start_application(startup=True)
    notice=other.tray.notice
    assert notice is not None and notice.isVisible()
    close(other,qapp)
    qapp.processEvents()
    assert other.tray.notice is None


def test_native_registry_startup_processes_and_disable(qapp,tmp_path):
    from startup_verification import startup_checks
    window=MainWindow(enable_tray=False)
    try:
        checks=[]
        def check(condition,name):
            assert condition,name
            checks.append(name)
        results=startup_checks(window,qapp,lambda predicate:pump(qapp,predicate,timeout=40),check,tmp_path)
        assert len(results)==2 and all(result['passed'] for result in results)
        assert len(checks)>40
    finally:
        close(window,qapp)

def test_capture_dismisses_notice_before_screen_snapshot(qapp,manager):
    window=MainWindow(enable_tray=True,startup_manager=manager)
    try:
        window.start_application(startup=True)
        notice=window.tray.notice
        assert notice.isVisible()
        window.begin_capture()
        assert not notice.isVisible() and window.capture_session is not None
        window.capture_session.finish(None,'취소')
        window.close()
        assert window.tray.notice_shown
        qapp.processEvents()
        assert window.tray.notice is None
    finally:
        close(window,qapp)

def test_startup_hotkey_conflict_notice_explains_recovery(qapp,manager):
    from screen_capture import GlobalCaptureHotkey
    blocker=GlobalCaptureHotkey(lambda:None,'Ctrl+F2')
    assert blocker.registered
    window=MainWindow(enable_tray=True,startup_manager=manager)
    try:
        window.start_application(startup=True)
        assert not window.isVisible() and not window.capture_hotkey.registered
        assert '단축키를 등록하지 못' in window.tray.notice.message.text()
        window.tray.open_action.trigger()
        assert window.isVisible()
    finally:
        blocker.close()
        close(window,qapp)
