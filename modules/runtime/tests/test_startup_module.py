"""Keep the explicitly selected workspace across Windows logon; no live Run writes."""
import sys
import pytest


@pytest.mark.parametrize('default,selected', [('ocr','menu'),('menu','menu'),('menu','ocr'),('menu','shipping')])
def test_launcher_keeps_selected_module_in_startup_command(qapp, tmp_path, monkeypatch, default, selected):
    import module_launcher
    from windows_startup import command_arguments, STARTUP_FLAG
    executable=tmp_path/'synthetic.exe';executable.write_bytes(b'not executable')
    monkeypatch.setattr(sys,'frozen',True,raising=False)
    monkeypatch.setattr(sys,'executable',str(executable))
    captured={}
    def run(application, **kwargs):captured.update(kwargs);return 0
    monkeypatch.setattr(module_launcher,'run',run)
    assert module_launcher.main(default, ['--module',selected,'--settings',str(tmp_path/'settings.ini'),'--database',str(tmp_path/'unused.db')])==0
    assert captured['mode']==selected
    command=captured['startup_manager'].desired_value()
    assert command_arguments(command.data)==[str(executable),STARTUP_FLAG,'--module',selected]
    assert not (tmp_path/'unused.db').exists()
    # Simulate logon arguments with the same EXE's original default entry point.
    assert module_launcher.main(default,command_arguments(command.data)[1:])==0
    assert captured['mode']==selected and captured['startup'] is True


@pytest.mark.parametrize('suffix',['',' --module menu',' --module ocr',' --module shipping'])
def test_old_and_explicit_registrations_are_read_and_rollback_preserves_exact_value(tmp_path,suffix):
    import winreg
    from windows_startup import WindowsStartup,RunValue,STARTUP_FLAG
    exe=tmp_path/'synthetic.exe';exe.write_bytes(b'not executable')
    class Backend:
        def __init__(self):self.value=RunValue(f'"{exe}" {STARTUP_FLAG}'+suffix,winreg.REG_SZ)
        def read(self):return self.value
        def write(self,value):self.value=value
    backend=Backend();manager=WindowsStartup(exe,backend,module='menu');before=manager.load()
    change=manager.apply(True,before);assert manager.load().enabled
    manager.rollback(change);assert backend.value==before.value


@pytest.mark.parametrize('command',[
    '--uniocr-startup --module unknown','--module menu --uniocr-startup',
    '--uniocr-startup --module menu extra','--uniocr-startup --module',
    '--uniocr-startup --module menu --settings private.ini'])
def test_new_registration_parser_still_refuses_foreign_arguments(tmp_path,command):
    import winreg
    from windows_startup import WindowsStartup,RunValue,StartupError
    class Backend:
        value=RunValue(f'"{tmp_path / "synthetic.exe"}" '+command,winreg.REG_SZ)
        def read(self):return self.value
        def write(self,value):raise AssertionError('Foreign value must not be written')
    with pytest.raises(StartupError):WindowsStartup(tmp_path/'synthetic.exe',Backend(),module='menu').load()


def test_same_exe_mode_transition_only_on_save_and_settings_failure_rolls_back(assembled,qapp,tmp_path,monkeypatch):
    import winreg
    from windows_startup import WindowsStartup,RunValue,STARTUP_FLAG,command_arguments
    from hotkey_settings import SettingsError
    from PySide6.QtCore import QPoint,QRect,Qt
    from PySide6.QtTest import QTest
    module=assembled();exe=tmp_path/'synthetic.exe';exe.write_bytes(b'not executable')
    class Backend:
        def __init__(self):self.value=RunValue(f'"{exe}" {STARTUP_FLAG} --module ocr',winreg.REG_SZ);self.writes=[]
        def read(self):return self.value
        def write(self,value):self.value=value;self.writes.append(value)
    backend=Backend();original=backend.value;module.ocr.startup_manager=WindowsStartup(exe,backend,module='menu')
    module.ocr.open_settings()
    assert 'UniOCR 단독' in module.ocr.startup_registered_label.text() and '실행 화면' in module.ocr.startup_help.text()
    qapp.processEvents();dialog=module.ocr.settings_dialog;button=module.ocr.shortcut_save_button
    assert dialog.rect().contains(QRect(button.mapTo(dialog,QPoint()),button.size())) and button.isVisible()
    if qapp.platformName()=='windows':assert dialog.screen().availableGeometry().contains(dialog.frameGeometry())
    assert dialog.grab().save(str(tmp_path/'startup-module-before.png'))
    assert not backend.writes;module.ocr.settings_dialog.reject();assert not backend.writes
    save=module.ocr.settings_store.save
    def fail(*args):raise SettingsError('합성 저장 실패')
    monkeypatch.setattr(module.ocr.settings_store,'save',fail)
    module.ocr.open_settings();QTest.mouseClick(module.ocr.shortcut_save_button,Qt.MouseButton.LeftButton)
    assert backend.value==original and module.ocr.settings_dialog is not None
    module.ocr.settings_dialog.reject();monkeypatch.setattr(module.ocr.settings_store,'save',save)
    module.ocr.open_settings();QTest.mouseClick(module.ocr.shortcut_save_button,Qt.MouseButton.LeftButton)
    assert command_arguments(backend.value.data)==[str(exe),STARTUP_FLAG,'--module','menu']
    module.ocr.open_settings();assert '업무돌이' in module.ocr.startup_registered_label.text()
    qapp.processEvents();assert module.ocr.settings_dialog.grab().save(str(tmp_path/'startup-module-after.png'))
    module.ocr.settings_dialog.reject()
