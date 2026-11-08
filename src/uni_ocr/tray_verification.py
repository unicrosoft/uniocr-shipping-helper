"""Opt-in tray QA with a real Qt event loop and workspace-only preferences."""
import json
from pathlib import Path
import subprocess
import sys
import time
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QSystemTrayIcon
from hotkey_settings import HotkeySettings


def tray_probe(destination):
    from app import MainWindow
    from capture_verification import fixture_image,capture_checks
    root=Path(destination)
    application=QApplication([])
    store=HotkeySettings(root/'settings.ini')
    store.save('Ctrl+Shift+F3')
    from startup_verification import isolated_startup
    window=MainWindow(store,enable_tray=True,startup_manager=isolated_startup())
    checks=[]
    result={'passed':False,'checks':checks,'screen_ratio':window.devicePixelRatioF()}
    def check(value,name):
        if not value:
            raise AssertionError(name)
        checks.append(name)
    def wait(predicate):
        deadline=time.monotonic()+25
        while time.monotonic()<deadline:
            application.processEvents()
            if predicate():
                return
            time.sleep(.02)
        raise TimeoutError('tray UI operation timed out')
    def exercise():
        try:
            window.show()
            check(window.tray.available and window.tray.icon.isVisible(),'Windows system tray is available and icon is registered')
            check(not application.quitOnLastWindowClosed(),'real Qt event loop stays active after the last window is hidden')
            check(not window.windowIcon().isNull() and not window.tray.icon.icon().isNull(),'application and tray use bundled UniOCR icon')
            window.start(None,0,image=fixture_image((900,400)))
            wait(lambda:not window.busy)
            window.view.select([0])
            window.view.zoom(1.2)
            previous=(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform(),window.worker.ocr)
            window.close()
            check(not window.isVisible() and window.thread.isRunning() and window.capture_hotkey.registered and not window.closing,'close hides to tray without stopping OCR worker or configured hotkey')
            heartbeat=[]
            QTimer.singleShot(100,lambda:heartbeat.append(True))
            wait(lambda:bool(heartbeat))
            check(not window.isVisible(),'tray-only application continues processing native and Qt events')
            window.tray.open_action.trigger()
            check(window.isVisible() and previous==(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform(),window.worker.ocr),'tray reopen restores existing document selection zoom and engine')
            window.open_settings()
            window.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F4'))
            QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
            check('Ctrl+Shift+F4' in window.tray.icon.toolTip(),'tray tooltip follows saved shortcut changes')
            root.joinpath('capture').mkdir()
            result['capture_environment']=capture_checks(window,application,wait,check,root/'capture',close_for_hotkey=True)
            window.close()
            window.tray.icon.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)
            check(window.isVisible(),'tray double-click opens the existing window')
            window.tray.menu.popup(window.mapToGlobal(window.rect().center()))
            application.processEvents()
            window.tray.menu.grab().save(str(root/'tray-menu.png'))
            window.tray.menu.hide()
            window.grab().save(str(root/'tray-window.png'))
            window.close()
            window.tray.quit_action.trigger()
            wait(lambda:not window.thread.isRunning() and not window.tray.icon.isVisible())
            check(not window.capture_hotkey.registered and not window.tray.icon.isVisible(),'full exit unregisters hotkey stops worker and removes tray icon')
            result['passed']=True
        except Exception as exc:
            result['error']=type(exc).__name__+': '+str(exc)
            from qa_capture_input import CaptureInputFailure
            if isinstance(exc,CaptureInputFailure):result['input_failure']=exc.details
            window.request_exit()
        finally:
            (root/'tray-probe.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    QTimer.singleShot(0,exercise)
    code=application.exec()
    return 0 if result['passed'] and code==0 else 1


def tray_checks(window,application,wait,check,root):
    window.capture_hotkey.close()
    destination=root/'tray-probe'
    destination.mkdir()
    command=([sys.executable,'--verify-tray',str(destination)] if getattr(sys,'frozen',False)
             else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-tray',str(destination)])
    process=subprocess.Popen(command,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        wait(lambda:process.poll() is not None)
        result=json.loads((destination/'tray-probe.json').read_text(encoding='utf-8'))
        passed=process.returncode==0 and result['passed']
        message='standalone tray process completes background capture reopen and full exit'
        if not passed:message+=': '+str(result.get('error') or 'child process failed without an error report')
        check(passed,message)
        for name in result['checks']:
            check(True,'tray process: '+name)
        return result
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=5)
