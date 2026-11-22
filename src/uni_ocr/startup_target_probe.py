"""Opt-in synthetic settings/logon QA. Never writes the Windows Run key."""
import json
import sys
from pathlib import Path
from uuid import uuid4
import winreg

from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest


def run(app, output, phase, startup=False):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from input_probe import wait_startup_backup
    from work_calendar.probe import finish_verification
    from windows_startup import WindowsStartup, WindowsRunValue, RunValue, STARTUP_FLAG, command_arguments

    root=Path(output).resolve()
    tag='workdori-startup-target-synthetic-v1'
    if phase=='create':
        if startup:raise ValueError('Registration must be an ordinary launch')
        root.mkdir(parents=True,exist_ok=False)
        key='Software\\UniOCR\\Verification\\'+uuid4().hex
        (root/'probe-key.json').write_text(json.dumps({'tag':tag,'key':key}),encoding='utf-8')
    else:
        prior=json.loads((root/'create.json').read_text(encoding='utf-8'))
        if not startup or not prior.get('passed') or prior.get('tag')!=tag:
            raise ValueError('Logon QA requires a successful synthetic registration')
        data=json.loads((root/'probe-key.json').read_text(encoding='utf-8'))
        key=data['key']
        if data.get('tag')!=tag or not key.startswith('Software\\UniOCR\\Verification\\') or len(key.rsplit('\\',1)[-1])!=32 or not key.rsplit('\\',1)[-1].isalnum():
            raise ValueError('Not an isolated verification registry leaf')
    backend=WindowsRunValue(key)
    manager=WindowsStartup(sys.executable,backend)
    if phase=='create':
        if backend.read() is not None:raise ValueError('Do not overwrite an existing verification value')
        old=root/'old'/'UniOCR.exe';old.parent.mkdir();old.write_bytes(b'synthetic path; never executed')
        backend.write(RunValue(f'"{old}" {STARTUP_FLAG}',winreg.REG_SZ))
    report={'tag':tag,'phase':phase,'passed':False,'frozen':bool(getattr(sys,'frozen',False)),
            'checks':[],'errors':[],'business_database_used':False,'real_Run_key_written':False,
            'scope':'isolated HKCU verification leaf and synthetic DBs; no physical reboot'}
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import urlsplit,unquote
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('DB outside synthetic root')
    sys.addaudithook(audit)
    def check(ok,name):
        report['checks'].append({'name':name,'passed':bool(ok)})
        if not ok:raise AssertionError(name)
    def observe(c,guard):
        def drive():
            try:
                wait_startup_backup(app,c)
                check(c.mode=='menu' and c.host.product_name=='업무돌이','logon opens Workdori composition')
                check([s.key for s in c.host.menu.specs]==['home','shipping','ocr','journal','calendar','reference','pallets','sales'],'eight integrated tabs')
                if startup:
                    check(not c.host.isVisible() if c.ocr.tray.available else c.host.isVisible(),'existing logon tray or visible fallback preserved')
                    c.ocr.reopen_window()
                original=backend.read()
                c.ocr.open_settings();app.processEvents()
                if phase=='create':
                    check('UniOCR.exe' in c.ocr.startup_registered_label.text(),'old standalone target is explicit')
                    check('업무돌이' in c.ocr.startup_target_label.text(),'next target is Workdori')
                    check(backend.read()==original,'opening settings does not replace target')
                    c.ocr.settings_dialog.reject();app.processEvents()
                    check(backend.read()==original,'cancel preserves old target')
                    c.ocr.open_settings();app.processEvents()
                else:
                    check(Path(sys.executable).name in c.ocr.startup_registered_label.text(),'fresh logon process reads saved Workdori target')
                    check(command_arguments(original.data)==[str(Path(sys.executable).absolute()),STARTUP_FLAG],'saved executable and logon switch preserved')
                dialog=c.ocr.settings_dialog
                check(dialog.grab().save(str(root/(phase+'-settings.png'))),'settings screenshot')
                check(dialog.rect().contains(c.ocr.shortcut_save_button.mapTo(dialog,c.ocr.shortcut_save_button.rect().bottomRight())),'save button within dialog')
                report['geometry']={'dpr':dialog.devicePixelRatioF(),'dialog':[dialog.width(),dialog.height()],
                    'available':[dialog.screen().availableGeometry().width(),dialog.screen().availableGeometry().height()]}
                check(dialog.height()<=dialog.screen().availableGeometry().height(),'settings fit available height')
                if phase=='create':
                    QTest.mouseClick(c.ocr.shortcut_save_button,Qt.MouseButton.LeftButton);app.processEvents()
                    check(c.ocr.settings_dialog is None,'unchanged hotkey does not block startup save')
                    check(command_arguments(backend.read().data)==[str(Path(sys.executable).absolute()),STARTUP_FLAG],'save replaces only isolated target with current EXE')
                    report['capture_hotkey_registered']=c.ocr.capture_hotkey.registered
                    if not c.ocr.capture_hotkey.registered:check('등록 실패' in c.ocr.status.text(),'hotkey failure remains visible')
                else:c.ocr.settings_dialog.reject()
                report['passed']=True
            except Exception as exc:
                report['errors'].append(type(exc).__name__+': '+str(exc))
                if c.ocr.settings_dialog is not None:c.ocr.settings_dialog.reject()
            finally:finish_verification(app,c,report)
        QTimer.singleShot(150,drive)
    try:
        code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',
                    journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',startup=startup,
                    startup_manager=manager,namespace='StartupQA-'+key.rsplit('\\',1)[-1][:20],observer=observe,show_errors=False)
        check(code==0,'owned process normal shutdown')
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=report['passed'] and not report['errors']
    (root/(phase+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
