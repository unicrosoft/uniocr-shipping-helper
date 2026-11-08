"""Opt-in settings/restart QA with a workspace-local preference file only."""
import json
from pathlib import Path
import subprocess
import sys
import time
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from hotkey_settings import HotkeySettings


def restart_probe(directory):
    from app import MainWindow
    root=Path(directory)
    application=QApplication([])
    from startup_verification import isolated_startup
    window=MainWindow(HotkeySettings(root/'settings.ini'),enable_tray=False,startup_manager=isolated_startup())
    result={'sequence':window.capture_sequence,'registered':window.capture_hotkey.registered}
    window.show()
    window.open_settings()
    application.processEvents()
    result['editor_sequence']=window.shortcut_editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
    window.settings_dialog.grab().save(str(root/'restarted-settings.png'))
    window.close()
    deadline=time.monotonic()+10
    while window.thread.isRunning() and time.monotonic()<deadline:
        application.processEvents()
        time.sleep(.02)
    result['closed']=not window.thread.isRunning() and not window.capture_hotkey.registered
    (root/'restart-probe.json').write_text(json.dumps(result,ensure_ascii=False),encoding='utf-8')
    return 0 if result['registered'] and result['closed'] else 1


def settings_checks(window,application,wait,check,root):
    from screen_capture import GlobalCaptureHotkey
    from capture_verification import capture_checks
    from hotkey_settings import SettingsError
    check(window.capture_sequence=='Ctrl+F2','unconfigured capture shortcut remains Ctrl+F2')
    original=(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform())
    old=window.capture_hotkey
    QTest.mouseClick(window.settings_button,Qt.MouseButton.LeftButton)
    window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F3'))
    QTest.keyClick(window.settings_dialog,Qt.Key.Key_Escape)
    check(window.capture_hotkey is old and old.registered and window.settings_store.load()[0]=='Ctrl+F2','settings cancel preserves original binding and preference')
    window.open_settings()
    window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+C'))
    QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
    check(window.settings_dialog is not None and '기존 기능' in window.shortcut_notice.text() and old.registered,'capture shortcut cannot override original copy shortcut')
    window.settings_dialog.reject()
    blocker=GlobalCaptureHotkey(lambda:None,'Ctrl+Shift+F3')
    try:
        check(blocker.registered,'controlled shortcut conflict is registered')
        window.open_settings()
        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F3'))
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        check(window.settings_dialog is not None and '등록하지 못했습니다' in window.shortcut_notice.text() and old.registered,'conflict displays GUI error and preserves current registration')
    finally:
        blocker.close()
    # Exercise the GUI's rollback with a controlled storage failure.
    store=window.settings_store
    class FailedStore:
        def save(self,sequence):
            raise SettingsError('설정을 저장하지 못했습니다. 기존 단축키를 유지합니다.')
    window.settings_store=FailedStore()
    try:
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        check(window.settings_dialog is not None and '저장하지 못했습니다' in window.shortcut_notice.text() and window.capture_hotkey is old and old.registered,'save failure keeps old binding and dialog open')
        available=GlobalCaptureHotkey(lambda:None,'Ctrl+Shift+F3')
        try:
            check(available.registered,'save failure releases the candidate registration')
        finally:
            available.close()
    finally:
        window.settings_store=store
    window.shortcut_editor.clear()
    window.shortcut_editor.setFocus()
    QTest.keyClick(window.shortcut_editor,Qt.Key.Key_F3,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
    check(window.shortcut_editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)=='Ctrl+Shift+F3','settings records actual keyboard combination')
    window.settings_dialog.grab().save(str(root/'settings.png'))
    QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
    check(window.settings_dialog is None and not old.registered and window.capture_sequence=='Ctrl+Shift+F3','saved custom shortcut replaces original registration')
    check(HotkeySettings(store.path).load()[0]=='Ctrl+Shift+F3','custom shortcut is persisted to isolated user-preference file')
    check(original==(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform()),'changing settings leaves document OCR selection and zoom untouched')
    # Repeat actual native capture with the new chord while a separate program is foreground.
    capture_root=root/'custom-shortcut'
    capture_root.mkdir()
    environment=capture_checks(window,application,wait,check,capture_root)
    window.capture_hotkey.close()
    probe_root=store.path.parent
    command=([sys.executable,'--verify-shortcut',str(probe_root)] if getattr(sys,'frozen',False)
             else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-shortcut',str(probe_root)])
    process=subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        wait(lambda:process.poll() is not None)
        probe=json.loads((probe_root/'restart-probe.json').read_text(encoding='utf-8'))
        check(process.returncode==0 and probe['sequence']=='Ctrl+Shift+F3' and probe['editor_sequence']=='Ctrl+Shift+F3' and probe['registered'] and probe['closed'],'fresh executable process reloads registers and displays saved custom shortcut')
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
    window.open_settings()
    QTest.mouseClick(window.shortcut_default_button,Qt.MouseButton.LeftButton)
    QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
    check(window.capture_sequence=='Ctrl+F2' and window.capture_hotkey.registered and HotkeySettings(store.path).load()[0]=='Ctrl+F2','GUI default button persists Ctrl+F2 and re-registers it')
    return {'restart_probe':probe,'custom_capture_environment':environment}
