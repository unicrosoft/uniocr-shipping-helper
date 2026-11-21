"""The shared opt-in Run slot must identify its current and next EXE."""
import winreg
import pytest

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest


@pytest.fixture(autouse=True)
def unavailable_capture_shortcut(monkeypatch):
    """Reproduce an occupied hotkey without depending on this PC's bindings."""
    import ocr_runtime
    from hotkey_settings import hotkey_spec
    class Hotkey:
        def __init__(self, callback, sequence):
            self.spec = hotkey_spec(sequence)
            self.registered = False
        def close(self): self.registered = False
    monkeypatch.setattr(ocr_runtime, 'GlobalCaptureHotkey', Hotkey)


def startup_fixture(module, tmp_path):
    from windows_startup import WindowsStartup, RunValue, STARTUP_FLAG
    old = tmp_path / 'previous release' / 'UniOCR.exe'
    current = tmp_path / 'new release' / '업무돌이.exe'
    for path in (old, current):
        path.parent.mkdir(parents=True)
        path.write_bytes(b'synthetic path; never executed')
    class Backend:
        def __init__(self):
            self.value = RunValue(f'"{old}" {STARTUP_FLAG}', winreg.REG_SZ)
            self.writes = []
        def read(self): return self.value
        def write(self, value):
            self.value = value
            self.writes.append(value)
    backend = Backend()
    manager = WindowsStartup(current, backend)
    module.ocr.startup_manager = manager
    return manager, backend, old, current


def test_workdori_shows_old_target_without_changing_it_on_open_or_cancel(assembled, tmp_path):
    module = assembled()
    manager, backend, old, current = startup_fixture(module, tmp_path)
    original = backend.value
    module.ocr.open_settings()
    assert old.name in module.ocr.startup_registered_label.text()
    assert str(old) in module.ocr.startup_registered_label.toolTip()
    assert '업무돌이' in module.ocr.startup_target_label.text()
    assert current.name in module.ocr.startup_target_label.text()
    assert '전환' in module.ocr.startup_help.text()
    assert module.ocr.startup_checkbox.isChecked()
    module.ocr.settings_dialog.reject()
    assert backend.value == original and backend.writes == []


def test_workdori_save_replaces_old_ocr_target_and_reopen_reads_current(assembled, tmp_path):
    from windows_startup import command_arguments, STARTUP_FLAG
    module = assembled()
    manager, backend, old, current = startup_fixture(module, tmp_path)
    module.ocr.open_settings()
    QTest.mouseClick(module.ocr.shortcut_save_button, Qt.MouseButton.LeftButton)
    assert module.ocr.settings_dialog is None
    assert command_arguments(backend.value.data) == [str(current), STARTUP_FLAG]
    assert len(backend.writes) == 1
    assert '업무돌이' in module.ocr.status.text() and '로그인' in module.ocr.status.text()
    assert not module.ocr.capture_hotkey.registered
    assert '등록 실패' in module.ocr.status.text()
    module.ocr.open_settings()
    assert current.name in module.ocr.startup_registered_label.text()
    assert '다른 실행 파일' not in module.ocr.startup_help.text()
    module.ocr.settings_dialog.reject()


def test_a_different_unavailable_shortcut_still_blocks_all_settings(assembled, tmp_path):
    from PySide6.QtGui import QKeySequence
    module = assembled()
    manager, backend, old, current = startup_fixture(module, tmp_path)
    original = backend.value
    module.ocr.open_settings()
    module.ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F9'))
    QTest.mouseClick(module.ocr.shortcut_save_button, Qt.MouseButton.LeftButton)
    assert module.ocr.settings_dialog is not None
    assert backend.value == original and not backend.writes
    assert '등록하지 못' in module.ocr.shortcut_notice.text()
    module.ocr.settings_dialog.reject()


def test_startup_target_preview_follows_checkbox_without_writing(assembled, tmp_path):
    module = assembled()
    manager, backend, old, current = startup_fixture(module, tmp_path)
    module.ocr.open_settings()
    module.ocr.startup_checkbox.setChecked(False)
    assert '자동 실행 안 함' in module.ocr.startup_target_label.text()
    assert not backend.writes
    module.ocr.settings_dialog.reject()


def test_save_failure_restores_previous_ocr_registration(assembled, tmp_path, monkeypatch):
    from hotkey_settings import SettingsError
    module = assembled()
    manager, backend, old, current = startup_fixture(module, tmp_path)
    original = backend.value
    def fail(*args): raise SettingsError('합성 설정 저장 실패')
    monkeypatch.setattr(module.ocr.settings_store, 'save', fail)
    module.ocr.open_settings()
    QTest.mouseClick(module.ocr.shortcut_save_button, Qt.MouseButton.LeftButton)
    assert module.ocr.settings_dialog is not None
    assert backend.value == original
    assert '실패' in module.ocr.shortcut_notice.text()
    module.ocr.settings_dialog.reject()
