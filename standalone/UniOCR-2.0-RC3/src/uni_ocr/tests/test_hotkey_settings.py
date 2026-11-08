import ctypes
import json
from pathlib import Path
import subprocess
import sys
import pytest
from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from app import MainWindow
from hotkey_settings import HotkeySettings, SettingsError, hotkey_spec
from screen_capture import GlobalCaptureHotkey
from test_app import qapp,pump,samples


@pytest.mark.parametrize('text,modifiers,key',[
    ('Ctrl+F2',2,0x71),('Ctrl+Shift+F3',6,0x72),('Alt+F10',1,0x79),
    ('Meta+F9',8,0x78),('Ctrl+Alt+K',3,0x4B),('Ctrl+9',2,0x39),
    ('F2',0,0x71),('Ctrl+Space',2,0x20),('Ctrl+Home',2,0x24),
    ('Alt+Left',1,0x25),('Ctrl+Ins',2,0x2D),('Ctrl+Num+2',2,0x62)])
def test_supported_global_chords(text,modifiers,key):
    spec=hotkey_spec(text)
    assert spec.signature==(modifiers,key)
    assert hotkey_spec(spec.sequence)==spec


@pytest.mark.parametrize('text',['','Ctrl','Ctrl+F2, Ctrl+F3','not-a-key','Ctrl+Unknown'])
def test_invalid_or_multiple_chords_rejected(text):
    with pytest.raises(ValueError):
        hotkey_spec(text)


def test_layout_punctuation_and_native_alias():
    plus=hotkey_spec('Ctrl++')
    assert plus.virtual_key>0 and plus.modifiers & 2
    assert hotkey_spec('Ctrl+Return').signature==hotkey_spec('Ctrl+Enter').signature


def test_preferences_default_and_targeted_write_across_processes(tmp_path):
    path=tmp_path/'private'/'settings.ini'
    store=HotkeySettings(path)
    assert store.load()==('Ctrl+F2','') and not path.exists()
    backend=store.backend()
    backend.setValue('future/keep','untouched')
    backend.sync()
    store.save('Ctrl+Shift+F3')
    code="from hotkey_settings import HotkeySettings;import sys;print(HotkeySettings(sys.argv[1]).load()[0])"
    result=subprocess.run([sys.executable,'-c',code,str(path)],cwd=Path(__file__).parents[1],capture_output=True,text=True)
    assert result.returncode==0 and result.stdout.strip()=='Ctrl+Shift+F3'
    assert HotkeySettings(path).backend().value('future/keep')=='untouched'
    store.save('Ctrl+F2')
    assert HotkeySettings(path).load()==('Ctrl+F2','')


def test_invalid_saved_value_falls_back_without_overwrite(tmp_path):
    store=HotkeySettings(tmp_path/'settings.ini')
    backend=store.backend()
    backend.setValue(store.KEY,'not-a-key')
    backend.sync()
    before=store.path.read_bytes()
    sequence,warning=store.load()
    assert sequence=='Ctrl+F2' and warning and store.path.read_bytes()==before
    store.save('Ctrl+Shift+F3')
    assert HotkeySettings(store.path).load()==('Ctrl+Shift+F3','')


def test_unwritable_settings_fails_without_erasing_other_file(tmp_path):
    blocker=tmp_path/'not-a-directory'
    blocker.write_bytes(b'preserve')
    store=HotkeySettings(blocker/'settings.ini')
    with pytest.raises(SettingsError):
        store.save('Ctrl+Shift+F3')
    assert blocker.read_bytes()==b'preserve'


def close(window,qapp):
    window.close()
    pump(qapp,lambda:not window.thread.isRunning())


def edit_and_save(window,sequence):
    window.open_settings()
    window.shortcut_editor.setKeySequence(QKeySequence(sequence))
    QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)


def test_settings_gui_cancel_save_reload_and_default(qapp,tmp_path,samples):
    store=HotkeySettings(tmp_path/'profile'/'settings.ini')
    window=MainWindow(store)
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original=(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform())
        QTest.mouseClick(window.settings_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None
        window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F3'))
        window.begin_capture()
        assert window.capture_session is None
        QTest.keyClick(window.settings_dialog,Qt.Key.Key_Escape)
        assert window.settings_dialog is None and store.load()[0]=='Ctrl+F2'
        assert not store.path.exists()
        old=window.capture_hotkey
        edit_and_save(window,'Ctrl+Shift+F3')
        assert window.settings_dialog is None and window.capture_sequence=='Ctrl+Shift+F3'
        assert window.capture_hotkey.registered and not old.registered
        assert 'Ctrl+Shift+F3' in window.capture_button.toolTip()
        available=GlobalCaptureHotkey(lambda:None,'Ctrl+F2')
        assert available.registered
        available.close()
        assert original==(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform())
    finally:
        close(window,qapp)
    restarted=MainWindow(HotkeySettings(store.path))
    restarted.show()
    try:
        assert restarted.capture_sequence=='Ctrl+Shift+F3' and restarted.capture_hotkey.registered
        restarted.open_settings()
        QTest.mouseClick(restarted.shortcut_default_button,Qt.MouseButton.LeftButton)
        QTest.mouseClick(restarted.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert restarted.capture_sequence=='Ctrl+F2' and store.load()[0]=='Ctrl+F2'
        # Saving the same native chord must reuse the existing registration.
        current=restarted.capture_hotkey
        edit_and_save(restarted,'Ctrl+F2')
        assert restarted.capture_hotkey is current and current.registered
    finally:
        close(restarted,qapp)


def test_actual_key_entry_in_settings(qapp,tmp_path):
    window=MainWindow(HotkeySettings(tmp_path/'settings.ini'))
    window.show()
    try:
        window.open_settings()
        window.shortcut_editor.setFocus()
        QTest.keyClick(window.shortcut_editor,Qt.Key.Key_F3,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
        assert window.shortcut_editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)=='Ctrl+Shift+F3'
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.capture_sequence=='Ctrl+Shift+F3' and window.settings_dialog is None
    finally:
        close(window,qapp)


def test_conflict_and_empty_input_leave_original_registered(qapp,tmp_path):
    store=HotkeySettings(tmp_path/'settings.ini')
    window=MainWindow(store)
    blocker=GlobalCaptureHotkey(lambda:None,'Ctrl+Shift+F3')
    assert blocker.registered
    try:
        old=window.capture_hotkey
        edit_and_save(window,'Ctrl+Shift+F3')
        assert window.settings_dialog is not None and '등록하지 못했습니다' in window.shortcut_notice.text()
        assert window.capture_hotkey is old and old.registered and not store.path.exists()
        window.shortcut_editor.clear()
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None and window.capture_hotkey is old and old.registered
    finally:
        blocker.close()
        close(window,qapp)


def test_save_failure_releases_candidate_and_preserves_original(qapp,tmp_path):
    class FailingStore(HotkeySettings):
        def save(self,sequence):
            raise SettingsError('설정을 저장하지 못했습니다. 기존 단축키를 유지합니다.')
    window=MainWindow(FailingStore(tmp_path/'settings.ini'))
    try:
        old=window.capture_hotkey
        edit_and_save(window,'Ctrl+Shift+F3')
        assert window.settings_dialog is not None and '저장하지 못했습니다' in window.shortcut_notice.text()
        assert window.capture_hotkey is old and old.registered and window.capture_sequence=='Ctrl+F2'
        available=GlobalCaptureHotkey(lambda:None,'Ctrl+Shift+F3')
        assert available.registered
        available.close()
    finally:
        close(window,qapp)


def test_startup_conflict_can_be_resolved_in_settings(qapp,tmp_path):
    blocker=GlobalCaptureHotkey(lambda:None,'Ctrl+F2')
    assert blocker.registered
    window=MainWindow(HotkeySettings(tmp_path/'settings.ini'))
    try:
        assert not window.capture_hotkey.registered
        edit_and_save(window,'Ctrl+Shift+F3')
        assert window.capture_hotkey.registered and window.capture_sequence=='Ctrl+Shift+F3'
    finally:
        blocker.close()
        close(window,qapp)


def test_deferred_activation_is_ignored_after_unregister(qapp):
    calls=[]
    hotkey=GlobalCaptureHotkey(lambda:calls.append(True),'Ctrl+Shift+F3')
    assert hotkey.registered
    hotkey.close()
    hotkey.activate()
    assert calls==[]

@pytest.mark.parametrize('sequence',['Ctrl+C','Ctrl+O','Ctrl+0','Ctrl++','Ctrl+-','Esc','Ctrl+Shift+='])
def test_existing_app_shortcuts_cannot_be_overridden(qapp,tmp_path,sequence):
    store=HotkeySettings(tmp_path/'settings.ini')
    window=MainWindow(store)
    try:
        old=window.capture_hotkey
        edit_and_save(window,sequence)
        assert window.settings_dialog is not None and '기존 기능' in window.shortcut_notice.text()
        assert window.capture_hotkey is old and old.registered and not store.path.exists()
    finally:
        close(window,qapp)


def test_saved_shortcut_cannot_hijack_existing_copy_at_startup(qapp,tmp_path):
    store=HotkeySettings(tmp_path/'settings.ini')
    store.save('Ctrl+C')
    before=store.path.read_bytes()
    window=MainWindow(store)
    try:
        assert window.capture_sequence=='Ctrl+F2' and window.capture_hotkey.registered
        assert '기존 기능' in window.status.text()
        assert store.path.read_bytes()==before
    finally:
        close(window,qapp)
