"""Opt-in real UI + close/restore + fresh-process QA; all SQLite paths audited."""
from pathlib import Path
import hashlib
import json
import os
import sys
import time
import shutil
import zipfile
import faulthandler
from dataclasses import asdict
from PySide6.QtCore import QTimer, Qt, QBuffer, QIODevice
from PySide6.QtGui import QImage, QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QFileDialog, QLineEdit, QPushButton


def run(app, output, phase):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from backup_ui import BackupSettings
    from daily_backup import DailyBackups
    from work_calendar.rules import Event
    from .service import WorkspaceBackups
    from .format import ROLES, DRAFT_ROLES, expanded, targets, connection
    from shipping_store import Shipment
    from contextlib import closing
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    report=dict(passed=False,frozen=bool(getattr(sys,'frozen',False)),phase=phase,
                scale=os.environ.get('QT_SCALE_FACTOR','1'),business_database_used=False,checks=[],errors=[])
    trace=(root/(phase+'-checks.jsonl')).open('w',encoding='utf-8')
    stack=(root/(phase+'-stacks.log')).open('w',encoding='utf-8')
    faulthandler.dump_traceback_later(90,repeat=True,file=stack)
    def audit(event,args):
        if event in ('socket.connect','socket.getaddrinfo'):raise PermissionError('Offline synthetic probe')
        if event!='sqlite3.connect' or str(args[0])==':memory:':return
        p=str(args[0])
        if p.startswith('file:'):
            from urllib.parse import urlsplit,unquote
            p=unquote(urlsplit(p).path).lstrip('/')
        if not Path(p).resolve().is_relative_to(root):raise PermissionError('QA DB outside isolated folder')
    sys.addaudithook(audit)
    paths=targets(root/'shipping.db',root/'journal.db',root/'calendar.db',root/'settings.ini')
    settings=HotkeySettings(paths['settings'])
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class Startup:
        def read(self):return None
        def write(self,_):raise AssertionError('No startup writes')
    from windows_startup import WindowsStartup
    def wait(predicate):
        until=time.monotonic()+70
        while time.monotonic()<until:
            app.processEvents();QTest.qWait(15)
            if predicate():return
        raise AssertionError('Timed out: '+str(predicate))
    def check(value,label):
        report['checks'].append(dict(name=label,passed=bool(value)))
        trace.write(json.dumps(report['checks'][-1],ensure_ascii=False)+'\n');trace.flush()
        if not value:raise AssertionError(label)
    def database_hashes():
        values={}
        full=expanded(paths)
        for role in (*ROLES[:3],*DRAFT_ROLES):
            if not full[role].exists():continue
            with closing(connection(full[role],readonly=True)) as c:
                values[role]=hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
        return values
    def capture(widget,name):
        app.processEvents();QTest.qWait(80)
        check(widget.grab().save(str(root/(name+'.png'))),'native screen '+name)
    def choose_file(dialog,path):
        # Exercise a real Qt picker without relying on native OS dialog automation.
        original=QFileDialog.getOpenFileName;timer=QTimer();timer.setInterval(50)
        configured=[False];started=time.monotonic()
        def choose():
            picker=QApplication.activeModalWidget()
            if isinstance(picker,QFileDialog):
                if not configured[0]:
                    picker.setDirectory(str(path.parent));configured[0]=True
                elif time.monotonic()-started>8:
                    capture(picker,'file-picker-failure');report['errors'].append('Qt file picker did not accept: '+str(picker.selectedFiles()));picker.reject()
                else:
                    # Changing directory loads asynchronously and can clear an early name.
                    # Type into the real filename control after that transition.
                    edit=picker.findChild(QLineEdit,'fileNameEdit')
                    if edit is not None:
                        edit.setFocus();edit.clear();QTest.keyClicks(edit,path.name)
                        if picker.selectedFiles():picker.accept()
        def open_picker(*args):
            return original(*args,options=QFileDialog.Option.DontUseNativeDialog)
        try:
            QFileDialog.getOpenFileName=open_picker
            timer.timeout.connect(choose);timer.start();dialog.open_archive.click()
            wait(lambda:not dialog.c.busy)
        finally:
            timer.stop();QFileDialog.getOpenFileName=original
    if phase=='create':BackupSettings(paths['settings'],paths['shipping']).save(str(root/'backups'),14)
    expected={} if phase=='create' else json.loads((root/'expected.json').read_text(encoding='utf-8'))
    restarted=[]
    def observe(m,guard):
        def drive():
            try:
                c=m.backups
                wait(lambda:c.attempt_day is not None and not c.busy)
                check(c.paths==expanded(paths),'explicit isolated paths for all seven saved stores')
                check(m.host.menu.select('journal'),'journal tab opens')
                check(m.host.menu.select('calendar'),'calendar tab opens')
                if phase=='create':
                    from proof_files import ProofFile
                    from uni_data import proof_storage
                    image=QImage(40,40,QImage.Format.Format_RGB32);image.fill(QColor('white'))
                    buf=QBuffer();buf.open(QIODevice.OpenModeFlag.WriteOnly);image.save(buf,'PNG');data=bytes(buf.data());buf.close()
                    from request_document import RequestPacket,SourceEvidence,PageEvidence
                    from request_storage import RegistrationEvidence
                    from shipping_store import Item
                    record=Shipment(customer='합성 백업 거래처',shipping_company='jiwoo',dispatch_method='jl',memo='보관할 출고 원문',
                        items=[Item('합성 종이컵','4','박스','합성 규격','합성 비고')])
                    packet=RequestPacket((SourceEvidence('a'*32,'synthetic-request.png','image/png',data,hashlib.sha256(data).hexdigest(),
                        (PageEvidence(0,40,40,0,data,(),()),)),),{'engine':'synthetic','offline':True})
                    record=m.store.register_request(record,RegistrationEvidence(packet,{'proposed':asdict(record)}))
                    record.tasks[0].state='done';record=m.store.save(record)
                    from jl_dispatch import seed
                    from uni_data import jl_review
                    draft=seed(record);draft.body='보존할 합성 수기 요청문'
                    jl_review.save(m.store,record,draft,0,manual=True)
                    proof_storage.add(m.store,record,'statement',[ProofFile('synthetic.png','image/png',data,hashlib.sha256(data).hexdigest())])
                    todo=m.journal_store.add_todo('보관할 할 일');m.journal_store.set_done(todo,True)
                    m.journal_store.add_entry('2026-11-13','보관할 일지 원문')
                    m.calendar_store.add(Event('말일 일정','2026-01-31',kind='monthly',color_key='purple'))
                    occurrence=m.calendar_store.occurrences('2026-02-28','2026-02-28')[0]
                    m.calendar_store.set_done(occurrence,True)
                    from draft_backup_probe import seed as seed_copies, verify as verify_copies, change_copy
                    expected['copies']=seed_copies(app,m,check,capture)
                    verify_copies(app,m,expected['copies'],check,capture)
                    expected['before']=database_hashes()
                    legacy=DailyBackups(paths['shipping'],root/'backups').manual(paths['settings'].read_bytes())['path']
                    m.journal.entries.body.setPlainText('백업 중에도 보존할 미저장 메모')
                    m.backup_button.click();wait(lambda:c.dialog is not None and not c.busy);d=c.dialog
                    check('저장되지 않은' in d.findChildren(type(d.coverage))[1].text() or '새 전체' in d.coverage.text(),'saved-only scope visible')
                    d.manual.click();wait(lambda:not c.busy)
                    check('완료' in c.status,'actual manual full backup success')
                    check(m.journal.entries.body.toPlainText()=='백업 중에도 보존할 미저장 메모','manual backup leaves journal draft')
                    point=next(p for p in c.points if p['purpose']=='manual' and not p['legacy'])
                    expected['archive']=point['path']
                    with zipfile.ZipFile(point['path']) as z:
                        manifest=json.loads(z.read('manifest.json'))
                        check(manifest['version']==2 and all(manifest['files'][role] for role in c.paths),'full archive 2 includes every normal and draft store')
                    m.store.get(record.id)
                    record.memo='복원 전 변경한 출고';m.store.save(record)
                    m.journal_store.add_todo('복원 전 변경한 할 일')
                    m.calendar_store.add(Event('복원 전 변경 일정','2026-11-13'))
                    change_copy(m,expected['copies'])
                    expected['changed']=database_hashes()
                    b=settings.backend();b.setValue('synthetic/restore','changed');b.sync();del b
                    # Real prior archive coexists in the same list; no new-format reinterpretation.
                    d.refresh.click();wait(lambda:not c.busy)
                    check(any(p['legacy'] and p['path']==legacy for p in c.points),'existing shipping archive listed')
                    service=WorkspaceBackups(paths,root/'backups');bad=service.root/'bad.workdori-backup.zip';bad.write_bytes(b'not a zip')
                    d.refresh.click();wait(lambda:not c.busy)
                    bad_index=next(i for i,p in enumerate(c.points) if not p['valid'])
                    d.list.setCurrentRow(bad_index);check(not d.restore.isEnabled(),'damaged archive restore disabled');capture(d,'damaged')
                    old_index=next(i for i,p in enumerate(c.points) if p['legacy'])
                    d.list.setCurrentRow(old_index);check('업무일지·달력 DB는 그대로' in d.detail.text(),'old archive limits visible');capture(d,'legacy')
                    d.verify.click();wait(lambda:not c.busy)
                    check(d.list.currentItem().data(Qt.ItemDataRole.UserRole)['valid'],'selected legacy archive reverified by original reader')
                    picked=root/'picked';picked.mkdir()
                    selected=picked/'selected.workdori-backup.zip';shutil.copyfile(expected['archive'],selected)
                    broken=picked/'broken.workdori-backup.zip';broken.write_bytes(b'not a zip')
                    choose_file(d,broken)
                    check(not d.restore.isEnabled() and not c.last_failed,'picked damaged file blocks restore without changing daily-backup state')
                    with zipfile.ZipFile(selected) as z:members={n:z.read(n) for n in z.namelist()}
                    manifest=json.loads(members['manifest.json']);manifest['workspace']='0'*64
                    members['manifest.json']=json.dumps(manifest).encode()
                    foreign=picked/'foreign.workdori-backup.zip'
                    with zipfile.ZipFile(foreign,'w') as z:
                        for name,value in members.items():z.writestr(name,value)
                    choose_file(d,foreign)
                    check(not d.restore.isEnabled() and '다른 업무 자료' in d.detail.text(),'picked foreign workspace rejected without rebinding')
                    choose_file(d,selected);expected['archive']=str(selected)
                    check(d.restore.isEnabled() and '파일 검사 완료' in d.detail.text(),'external picked archive validated and selected')
                    d.verify.click();wait(lambda:not c.busy)
                    check(d.list.currentItem().data(Qt.ItemDataRole.UserRole)['valid'],'picked file explicit reinspection succeeds')
                    check(m.journal.entries.body.toPlainText()=='백업 중에도 보존할 미저장 메모','file picker and inspection preserve draft')
                    from uni_ui.design import COLORS
                    for name in ('dark','light'):
                        m.host.theme_choice.setCurrentIndex(m.host.theme_choice.findData(name))
                        check(d.property('settingsBackupDesign') and d.palette().color(d.backgroundRole()).name()==COLORS['canvas'].lower(),'explicit common light remains under '+name+' host')
                        area=d.screen().availableGeometry()
                        d.resize(min(940,area.width()-32),min(700,area.height()-48));capture(d,name+'-full')
                        d.resize(640,min(480,area.height()-48));capture(d,name+'-small')
                        check(d.rect().contains(d.restore.mapTo(d,d.restore.rect().bottomRight())),'fixed action fits '+name)
                    # A rejected existing input guard prevents exit and all replacement.
                    original=m.journal.prepare_close;m.journal.prepare_close=lambda:False
                    import workspace_backup.ui as ui
                    original_ask=ui.ask;ui.ask=lambda *_:True
                    d.restore.click();app.processEvents()
                    check(c.pending_restore is None and not m.ocr.closing,'unsaved input veto preserves current session')
                    check(m.journal.entries.body.toPlainText()=='백업 중에도 보존할 미저장 메모','veto retains actual draft')
                    ui.ask=original_ask;m.journal.prepare_close=original
                    m.journal.entries.body.setPlainText(m.journal.entries.original)
                    c.show();wait(lambda:not c.busy);d=c.dialog
                    choose_file(d,Path(expected['archive']))
                elif phase=='reopen':
                    check(database_hashes()==expected['before'],'fresh process restored all DBs plus original proof/history')
                    from draft_backup_probe import verify as verify_copies
                    verify_copies(app,m,expected['copies'],check,capture)
                    m.backup_button.click();wait(lambda:c.dialog is not None and not c.busy);d=c.dialog
                    d.recovery.click();wait(lambda:not c.busy)
                    check(c.points and all(p['purpose']=='before-restore' for p in c.points),'recovery points listed explicitly')
                    d.list.setCurrentRow(0)
                    capture(d,'before-restore-choice')
                else:
                    check(database_hashes()==expected['changed'],'fresh process returned to exact pre-restore DBs')
                    from draft_backup_probe import verify as verify_copies
                    verify_copies(app,m,expected['copies'],check,capture,changed=True)
                    backend=settings.backend();backend.sync();check(backend.value('synthetic/restore')=='changed','pre-restore settings returned');del backend
                    m.request_exit();return
                def confirm_checked():
                    box=QApplication.activeModalWidget()
                    from uni_ui.design import Prompt
                    if isinstance(box,Prompt):
                        app.processEvents()
                        area=box.screen().availableGeometry()
                        check(area.contains(box.frameGeometry()),'restore approval fits actual available screen')
                        for control in (*box.buttons.values(),box.findChild(QPushButton,'closeDialog')):
                            check(control is not None and area.contains(control.mapToGlobal(control.rect().center())),'approval action physically on screen')
                        capture(box,'restore-confirmation-'+phase)
                        check(box.buttons['cancel'].text()=='취소' and box.buttons['cancel'].isDefault(),'restore confirmation defaults to cancel')
                        check(list(box.buttons)==['confirm','cancel'] and box.buttons['confirm'].text()=='복원 준비','same explicit restore actions')
                        box.buttons['confirm'].click();return
                    if not isinstance(box,QMessageBox):report['errors'].append('Confirmation missing');app.quit();return
                    capture(box,'restore-confirmation-'+phase)
                    check(box.defaultButton().text()=='취소','restore confirmation defaults to cancel')
                    next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.ButtonRole.AcceptRole).click()
                def confirm():
                    try:confirm_checked()
                    except Exception as exc:
                        report['errors'].append(type(exc).__name__+': '+str(exc))
                        box=QApplication.activeModalWidget()
                        if box is not None:box.reject()
                        app.quit()
                if phase=='create':(root/'expected.json').write_text(json.dumps(expected,indent=2),encoding='utf-8')
                QTimer.singleShot(80,confirm);d.restore.click()
                check(c.pending_restore is not None and m.ocr.exit_requested,'explicit restore goes through real shutdown')
            except Exception as exc:
                report['errors'].append(type(exc).__name__+': '+str(exc))
                print('BACKUP PROBE ERROR: '+report['errors'][-1],flush=True)
                if m.journal is not None:m.journal.entries.body.setPlainText(m.journal.entries.original)
                m.request_exit();app.quit()
        QTimer.singleShot(100,drive)
    try:
        code=launch(app,mode='menu',settings_store=settings,database=paths['shipping'],journal_path=paths['journal'],calendar_path=paths['calendar'],
                    startup_manager=WindowsStartup(backend=Startup()),enable_tray=False,guard_factory=Guard,observer=observe,
                    show_errors=False,restart=lambda:restarted.append(True))
        if phase in ('create','reopen'):
            check(bool(restarted),'restart requested only after closed restore boundary')
            target=expected['before'] if phase=='create' else expected['changed']
            check(database_hashes()==target,'closed restore verified before next launch')
        report['passed']=code==0 and not report['errors'] and all(c['passed'] for c in report['checks'])
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    (root/(phase+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    trace.close()
    faulthandler.cancel_dump_traceback_later();stack.close()
    return 0 if report['passed'] else 1
