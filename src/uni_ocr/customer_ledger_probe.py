"""Opt-in real menu/source/frozen report + restore/restart in owned fixtures."""
from contextlib import closing
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sys,time
from PySide6.QtCore import QTimer,QDate,QPoint,QRect,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog


def run(app,output,phase='create'):
    from module_launcher import run as launch
    from module_verification import install_test_guard,MemoryRun
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from shipping_store import ShippingStore
    from customer_ledger_probe_data import seed
    from customer_ledger_data import Spec,read
    from customer_ledger_ui import CustomerLedgerDialog,ExceptionsDialog
    from work_calendar.rules import Event
    from uni_data import proof_storage,proof_review
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not(root/'expected.json').is_file():raise ValueError('Use a completed owned customer ledger profile')
    install_test_guard(root);checks=[];errors=[];expected={}
    def check(value,name):
        checks.append(dict(name=name,passed=bool(value)))
        (root/(phase+'-progress.json')).write_text(json.dumps(checks[-1]),encoding='utf-8')
        if not value:raise AssertionError(name)
    def wait(predicate):
        end=time.monotonic()+45
        while time.monotonic()<end:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise AssertionError('Customer ledger read worker timeout')
    def capture(w,name):
        for _ in range(3):app.processEvents()
        check(w.grab().save(str(root/(phase+'-'+name+'.png'))),'actual Qt capture '+name)
    def logical(store):return hashlib.sha256('\n'.join(store.connection.iterdump()).encode('utf-8')).hexdigest()
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,guard):
        def drive():
            nonlocal expected
            d=None
            try:
                wait_startup_backup(app,c);check(c.host.menu.select('shipping'),'existing shipping menu selected');s=c.store;w=c.shipping.workspace
                if phase=='create':
                    values=seed(s);expected=dict(sale_id=values['sale']['id'],sale_revision=values['sale']['revision'],aj_id=values['aj']['id'],aj_revision=values['aj']['revision'],source_id=values['source'].id,proof=values['proof'])
                    c.host.menu.select('journal');todo=c.journal_store.add_todo('합성 월간 보존 할 일');c.journal_store.set_done(todo,True)
                    c.journal_store.add_entry('2026-11-22','합성 직접 작성 업무일지 보존')
                    c.host.menu.select('calendar');c.calendar_store.add(Event('합성 월간 반복','2026-01-31',kind='monthly',color_key='purple'));occ=c.calendar_store.occurrences('2026-02-28','2026-02-28')[-1];c.calendar_store.set_done(occ,True)
                    c.host.menu.select('shipping')
                    expected['token']=read(s.path,Spec('2026-11-01','2026-11-30'))['token'];expected['logical']=logical(s)
                    expected['proof_sha']=hashlib.sha256(proof_storage.load(s,expected['source_id'],expected['proof']).data).hexdigest()
                    expected['sale']=s.sales.get(expected['sale_id']);expected['history']=s.sales.history(expected['sale_id'])
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(logical(s)==expected['logical'],'fresh process restores every DB table and original BLOB')
                    check(s.sales.get(expected['sale_id'])==expected['sale'] and s.sales.history(expected['sale_id'])==expected['history'],'fresh process historical price manual amount and sales revisions preserved')
                    check(hashlib.sha256(proof_storage.load(s,expected['source_id'],expected['proof']).data).hexdigest()==expected['proof_sha'],'proof original accessible after actual restore and restart')
                    check('1O' in json.dumps(proof_review.read(s,expected['source_id'],expected['proof'])['raw'],ensure_ascii=False),'original OCR uncertain text preserved')
                    c.host.menu.select('journal');check(c.journal_store.entries('2026-11-22'),'journal restored');check(c.journal_store.todos()[-1]['done'],'todo completion restored')
                    c.host.menu.select('calendar');occ=c.calendar_store.occurrences('2026-02-28','2026-02-28')[-1];check(occ.done and occ.event.color_key=='purple','calendar occurrence completion and color restored');c.host.menu.select('shipping')
                before=logical(s);w.day.setDate(QDate(2026,11,15));c.host.showMaximized()
                def visit():
                    nonlocal d
                    try:
                        d=w.closing_dialog;check(isinstance(d,CustomerLedgerDialog),'actual tools menu opens customer ledger')
                        wait(lambda:not d.busy and d.snapshot is not None)
                        check(d.snapshot['token']==expected['token'],'snapshot restored across process restart')
                        customer=s.sales.get(expected['sale_id'])['value']['parties']['customer_id'];key=('jiwoo',customer,'')
                        d.groups.selectRow(next(i for i,g in enumerate(d.snapshot['groups']) if g['key']==key));g=d.group()
                        check(len(d.snapshot['groups'])==3,'company and same-name customer identities separated')
                        check(g['count']==3 and g['lines']==6,'sales count and item line count distinct')
                        check(g['totals']==dict(included='2000',excluded='1050000',unknown='0'),'manual historical zero and tax-separated subtotals')
                        check(len(g['excluded'])==2 and len(g['unknown'])==2,'cancelled and undated records not hidden')
                        check(d.records.table.columnWidth(0)>=d.records.table.fontMetrics().horizontalAdvance('2026-11-30')+40,'date fits measured font width')
                        capture(d,'ledger')
                        d.records.table.selectRow(0);d.evidence.click();wait(lambda:not d.busy)
                        check(d.evidence_dialog and '900,000원' in d.evidence_dialog.browser.toPlainText(),'stored manual price and history evidence')
                        capture(d.evidence_dialog,'evidence');d.evidence_dialog.reject();app.processEvents()
                        d.exclusions.click();wait(lambda:not d.busy);child=d.child_dialog
                        check(isinstance(child,ExceptionsDialog) and len(child.records.rows)==4,'selected group exclusions only')
                        capture(child,'exceptions');child.reject();app.processEvents()
                        old=d.snapshot;d.search.setText('0000000001')
                        check(not d.preview.isEnabled() and d.snapshot is old,'pending criteria preserve prior display and block preview')
                        d.query.click();wait(lambda:not d.busy);check(len(d.snapshot['groups'])==1 and d.group()['key'][1]!=customer,'business-number search selects distinct same-name customer')
                        capture(d,'same-name');d.search.clear();d.query.click();wait(lambda:not d.busy)
                        d.groups.selectRow(next(i for i,g in enumerate(d.snapshot['groups']) if g['key']==key))
                        d.preview.click();wait(lambda:not d.busy);body=d.child_dialog.browser.toPlainText()
                        check('선택 거래처 1곳' in body and '1,050,000원' in body and '70,000원' not in body and '123,456원' not in body,'preview whole selected group not other customer or period')
                        check(not d.child_dialog.print_button.isEnabled(),'physical printing remains disabled');capture(d.child_dialog,'preview');d.child_dialog.reject();app.processEvents()
                        d.search.setText('조회없음');d.query.click();wait(lambda:not d.busy)
                        check(not d.group() and not d.preview.isEnabled() and not d.records.rows,'empty results clear stale selection');capture(d,'empty')
                        d.search.clear();d.query.click();wait(lambda:not d.busy);d.resize(640,480);app.processEvents();capture(d,'small')
                        for b in (d.exclusions,d.preview,d.evidence,d.close_button):check(d.rect().contains(QRect(b.mapTo(d,QPoint()),b.size())),'fixed ledger action accessible')
                        check(s.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB13 current format')
                        check(logical(s)==before,'query selection preview and evidence never write any DB table')
                    except Exception as exc:
                        errors.append(type(exc).__name__+': '+str(exc))
                        if d:capture(d,'failure')
                    finally:
                        if d:
                            if d.evidence_dialog:d.evidence_dialog.reject()
                            if d.child_dialog:d.child_dialog.reject()
                            d.reject();wait(lambda:not d.busy)
                QTimer.singleShot(0,visit);w.customer_ledger_action.trigger();check(w.closing_dialog is None,'owned report window normal cleanup')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc));capture(c.host,'host-failure')
            finally:
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='CustomerLedgerQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            from daily_backup import digest
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini');service=WorkspaceBackups(paths,root/'backups')
            point=service.create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path']
            checksum=digest(point);check(service.verify(point)['files']['shipping'] is not None,'full backup archive integrity')
            with closing(ShippingStore(paths['shipping'])) as s:
                s.sales.cancel(expected['sale_id'],expected['sale_revision'],'합성 복원 전 취소');s.pallets.cancel_document(expected['aj_id'],expected['aj_revision'],why='합성 복원 전 취소')
            before={k:digest(p) if p.exists() else None for k,p in paths.items()}
            def fault(step):
                if step=='journal':raise RuntimeError('synthetic interrupted restore')
            try:restore(paths,point,checkpoint=fault)
            except RuntimeError:pass
            else:raise AssertionError('Injected restore did not fail')
            check({k:digest(p) if p.exists() else None for k,p in paths.items()}==before,'interrupted restore rolls every file back')
            undo=restore(paths,point);check(Path(undo).is_file() and digest(point)==checksum,'actual full restore with preserved undo/archive')
            check(read(paths['shipping'],Spec('2026-11-01','2026-11-30'))['token']==expected['token'],'actual restored customer ledger values and all exception rows match')
            with closing(ShippingStore(paths['shipping'])) as s:check(logical(s)==expected['logical'],'actual restored complete DB and originals match')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed'] else 1
