"""Workspace preferences and a separate HKCU verification leaf, never the Run key."""
import json
from pathlib import Path
import subprocess
import sys
import time
import uuid
import winreg
from PySide6.QtCore import QTimer,Qt,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from hotkey_settings import HotkeySettings
from windows_startup import WindowsStartup,WindowsRunValue,STARTUP_FLAG,command_arguments


class MemoryRunValue:
    def __init__(self,value=None):
        self.value=value
    def read(self):
        return self.value
    def write(self,value):
        self.value=value


def isolated_startup():
    return WindowsStartup(sys.executable,MemoryRunValue())


def startup_probe(destination,startup=False):
    from app import MainWindow
    from capture_verification import capture_checks
    root=Path(destination)
    key=json.loads((root/'probe-key.json').read_text(encoding='utf-8'))['key']
    if not key.startswith('Software\\UniOCR\\Verification\\') or not key.rsplit('\\',1)[-1].isalnum():
        raise ValueError('Not an isolated verification registry key')
    backend=WindowsRunValue(key)
    manager=WindowsStartup(sys.executable,backend)
    application=QApplication([])
    store=HotkeySettings(root/'settings.ini')
    window=MainWindow(store,enable_tray=True,startup_manager=manager)
    checks=[]
    result={'passed':False,'checks':checks,'startup':startup}
    def check(value,name):
        if not value:
            raise AssertionError(name)
        checks.append(name)
    def wait(predicate):
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            application.processEvents()
            if predicate():
                return
            time.sleep(.02)
        raise TimeoutError('startup verification timed out')
    window.start_application(startup=startup)
    def exercise():
        try:
            check(window.tray.available and window.tray.icon.isVisible(),'startup option keeps tray icon available')
            if not startup:
                check(window.isVisible() and not manager.load().enabled,'first launch is visible and autostart defaults off')
                window.open_settings()
                check(window.startup_checkbox.isEnabled() and not window.startup_checkbox.isChecked(),'settings starts with unchecked autostart option')
                QTest.mouseClick(window.startup_checkbox,Qt.MouseButton.LeftButton,pos=QPoint(8,window.startup_checkbox.height()//2))
                check(window.startup_checkbox.isChecked(),'GUI click selects startup option')
                from PySide6.QtGui import QKeySequence
                window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F5'))
                window.settings_dialog.grab().save(str(root/'startup-settings.png'))
                QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
                if window.settings_dialog is not None:
                    raise AssertionError('Settings save failed: '+window.shortcut_notice.text())
                value=backend.read()
                args=command_arguments(value.data)
                check(window.settings_dialog is None and manager.load().enabled and args==[str(Path(sys.executable).absolute()),STARTUP_FLAG],'GUI enables quoted executable logon command in isolated registry')
                result['command']=value.data
            else:
                check(not window.isVisible() and window.capture_hotkey.registered and manager.load().enabled,'startup switch starts hidden with saved shortcut active')
                notice=window.tray.notice
                check(notice is not None and notice.isVisible() and notice.timer.interval()==5000,'startup shows exactly one five-second controlled notice')
                notice.grab().save(str(root/'startup-notice.png'))
                started=time.monotonic()
                wait(lambda:window.tray.notice is None)
                elapsed=time.monotonic()-started
                check(elapsed>=4.8 and elapsed<8,'notice closes automatically after five seconds')
                result['notice_elapsed_seconds']=round(elapsed,3)
                window.tray.notify_background()
                check(window.tray.notice is None,'repeated tray transitions never recreate the notice in this run')
                capture_root=root/'startup-capture'
                capture_root.mkdir()
                result['capture_environment']=capture_checks(window,application,wait,check,capture_root,close_for_hotkey=True)
                window.reopen_window()
                window.open_settings()
                check(window.startup_checkbox.isChecked(),'restarted application reads enabled startup state')
                QTest.mouseClick(window.startup_checkbox,Qt.MouseButton.LeftButton,pos=QPoint(8,window.startup_checkbox.height()//2))
                QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
                check(backend.read() is None and not manager.load().enabled,'GUI disables only its own isolated logon entry')
            window.settings_dialog.grab().save(str(root/'startup-settings.png')) if window.settings_dialog is not None else None
            window.request_exit()
            wait(lambda:not window.thread.isRunning() and not window.tray.icon.isVisible())
            check(not window.capture_hotkey.registered,'full exit releases startup process hotkey')
            result['passed']=True
        except Exception as exc:
            result['error']=type(exc).__name__+': '+str(exc)
            window.request_exit()
        finally:
            (root/('startup-probe.json' if startup else 'registration-probe.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    QTimer.singleShot(0,exercise)
    code=application.exec()
    return 0 if code==0 and result['passed'] else 1


def startup_checks(window,application,wait,check,root):
    window.capture_hotkey.close()
    destination=root/'startup-probe'
    destination.mkdir()
    key='Software\\UniOCR\\Verification\\'+uuid.uuid4().hex
    (destination/'probe-key.json').write_text(json.dumps({'key':key}),encoding='utf-8')
    backend=WindowsRunValue(key)
    results=[]
    try:
        for startup in (False,True):
            args=['--verify-startup',str(destination)] + ([STARTUP_FLAG] if startup else [])
            command=([sys.executable,*args] if getattr(sys,'frozen',False)
                     else [sys.executable,str(Path(__file__).with_name('app.py')),*args])
            process=subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
            try:
                wait(lambda:process.poll() is not None)
                result=json.loads((destination/('startup-probe.json' if startup else 'registration-probe.json')).read_text(encoding='utf-8'))
                check(process.returncode==0 and result['passed'],'standalone startup process: '+('tray launch' if startup else 'registration'))
                for name in result['checks']:
                    check(True,'startup process: '+name)
                results.append(result)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)
        check(backend.read() is None,'isolated registry is off after GUI disable')
        return results
    finally:
        backend.write(None)
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER,key)
        except FileNotFoundError:
            pass
