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
    from annual_closing_probe_data import seed
    from annual_closing_data import Spec,read
    from annual_closing_ui import AnnualClosingDialog,RecordsDialog
    from work_calendar.rules import Event
    from uni_data import proof_storage,proof_review
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not(root/'expected.json').is_file():raise ValueError('Use a completed owned annual report profile')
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
        raise AssertionError('Annual read worker timeout')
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
                    expected['token']=read(s.path,Spec(2026))['token'];expected['logical']=logical(s)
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
                        d=w.closing_dialog;check(isinstance(d,AnnualClosingDialog),'actual tools menu opens annual report')
                        wait(lambda:not d.busy and d.snapshot is not None)
                        check(d.snapshot['token']==expected['token'],'annual snapshot preserved across restart')
                        check(len(d.snapshot['rows'])==12 and len(d.snapshot['unknown'])==2,'whole year and undated rows kept separate')
                        index=next(i for i,g in enumerate(d.snapshot['groups']) if g['key']==('jiwoo',s.sales.get(expected['sale_id'])['value']['parties']['customer_id'],'excluded'))
                        d.groups.selectRow(index);g=d.snapshot['groups'][index]
                        check(g['amount']=='1566666' and g['months'][0]['amount']=='111111' and g['months'][11]['amount']=='333333','January December manual values and annual conservation')
                        check(d.months.rowCount()==12,'all twelve months present');capture(d,'sales')
                        d.months.selectRow(0);d.detail.click();wait(lambda:not d.busy)
                        check(isinstance(d.child_dialog,RecordsDialog),'explicit selected month records')
                        records=d.child_dialog;check(len(records.records.rows)==1,'only chosen group and month records')
                        capture(records,'records');records.records.table.selectRow(0);records.evidence.click();wait(lambda:not d.busy)
                        check(d.evidence_dialog and '111,111원' in d.evidence_dialog.browser.toPlainText(),'stored price manual amount and history evidence')
                        capture(d.evidence_dialog,'evidence');d.evidence_dialog.reject();records.reject();app.processEvents()
                        old=d.snapshot;d.year.setValue(2024);check(not d.preview.isEnabled() and d.snapshot is old,'pending condition does not overwrite result')
                        d.query.click();wait(lambda:not d.busy);check(any(g['months'][1]['amount']=='444444' for g in d.snapshot['groups']),'leap-year Feb29 real stored record')
                        d.year.setValue(2026);d.query.click();wait(lambda:not d.busy)
                        d.preview.click();wait(lambda:not d.busy);check(d.child_dialog and '12월' in d.child_dialog.browser.toPlainText() and '333,333원' in d.child_dialog.browser.toPlainText(),'preview whole year and all groups')
                        check(not d.child_dialog.print_button.isEnabled(),'actual printing remains disabled');capture(d.child_dialog,'preview');d.child_dialog.reject();app.processEvents()
                        for kind,name in [('freight','freight'),('aj','aj')]:
                            d.tabs[kind].click();check(not d.preview.isEnabled(),'kind change requires explicit query '+kind)
                            d.query.click();wait(lambda:not d.busy);capture(d,name)
                        check(any(g['amount']=='20' for g in d.snapshot['groups']),'only current actual AJ12 plus8, not review stale candidate or cancel')
                        d.basis.setCurrentIndex(d.basis.findData('actual'));d.query.click();wait(lambda:not d.busy)
                        d.unknown.click();wait(lambda:not d.busy);check(d.child_dialog and any(r['stated']=='1O' for r in d.child_dialog.records.rows),'unknown dates and literal OCR candidate retained')
                        capture(d.child_dialog,'unknown');d.child_dialog.reject();app.processEvents()
                        d.resize(640,480);app.processEvents();capture(d,'small')
                        for b in (d.detail,d.unknown,d.preview,d.close_button):check(d.rect().contains(QRect(b.mapTo(d,QPoint()),b.size())),'fixed annual action accessible')
                        check(s.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB13 current format')
                        check(logical(s)==before,'view selection scopes and previews never change any DB table')
                    except Exception as exc:
                        errors.append(type(exc).__name__+': '+str(exc))
                        if d:capture(d,'failure')
                    finally:
                        if d:
                            if d.evidence_dialog:d.evidence_dialog.reject()
                            if d.child_dialog:d.child_dialog.reject()
                            d.reject();wait(lambda:not d.busy)
                QTimer.singleShot(0,visit);w.annual_closing_action.trigger();check(w.closing_dialog is None,'owned report window normal cleanup')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc));capture(c.host,'host-failure')
            finally:
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='AnnualQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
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
            check(read(paths['shipping'],Spec(2026))['token']==expected['token'],'actual restored annual values and all exception rows match')
            with closing(ShippingStore(paths['shipping'])) as s:check(logical(s)==expected['logical'],'actual restored complete DB and originals match')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed'] else 1
