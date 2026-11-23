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
    from monthly_closing_probe_data import seed
    from monthly_closing_data import Spec,read
    from monthly_closing_ui import MonthlyClosingDialog,ScopeDialog
    from work_calendar.rules import Event
    from uni_data import proof_storage,proof_review
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not(root/'expected.json').is_file():raise ValueError('Use a completed owned monthly report profile')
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
        raise AssertionError('Monthly read worker timeout')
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
                        d=w.closing_dialog;check(isinstance(d,MonthlyClosingDialog),'actual tools menu opens monthly report')
                        wait(lambda:not d.busy and d.snapshot is not None)
                        check(d.snapshot['token']==expected['token'],'whole snapshot same across separate process')
                        check(len(d.snapshot['sales'])==6 and len(d.snapshot['unknown']['sales'])==2,'whole items cancel and undated draft kept separate')
                        check('900,000원' in d.sales_total.toPlainText(),'manual historical amount visible')
                        capture(d,'sales')
                        QTest.mouseClick(d.ops_tab,Qt.MouseButton.LeftButton);app.processEvents();capture(d,'freight-aj')
                        transport_text='\n'.join(d.freight_table.table.item(i,3).text() for i in range(d.freight_table.table.rowCount()))
                        check('원출고 취소' in transport_text and any('★' in d.freight_table.table.item(i,0).text() for i in range(d.freight_table.table.rowCount())),'transport cancellation and urgent meaning retained')
                        old=d.snapshot;d.carrier.setCurrentIndex(d.carrier.findData('jl'));check(not d.scope_button.isEnabled() and d.snapshot is old,'pending condition preserves old display and blocks preview')
                        d.query.click();wait(lambda:not d.busy)
                        check(d.snapshot['aj']==old['aj'] and d.snapshot['sales']==old['sales'],'carrier does not affect AJ or sales')
                        seen=[];scope_errors=[]
                        def take_scope():
                            modal=QApplication.activeModalWidget()
                            try:
                                check(isinstance(modal,ScopeDialog),'actual independent output scope modal');capture(modal,'scope');seen.append(True);modal.go.click()
                            except Exception as exc:
                                scope_errors.append(str(exc))
                                if modal:modal.reject()
                        QTimer.singleShot(0,take_scope);d.scope_button.click();wait(lambda:not d.busy)
                        check(bool(seen) and not scope_errors and d.child_dialog is not None,'explicit scope then real snapshot preview')
                        child=d.child_dialog;body=child.browser.toPlainText();check('250,000원' not in body and '180,000원' in body,'existing JL saved fare used, not reference')
                        check('실제 소계 제외' in body and '1O' in body,'AJ unconfirmed literal quantity visible, never actual subtotal')
                        check(not child.print_button.isEnabled(),'company printing remains unimplemented');capture(child,'preview');child.reject();app.processEvents()
                        d.aj_table.table.setCurrentCell(0,0);d.aj_evidence.click();wait(lambda:not d.busy)
                        check(d.child_dialog is not None,'explicit AJ evidence operation');capture(d.child_dialog,'aj-evidence');d.child_dialog.reject();app.processEvents()
                        index=next(i for i,r in enumerate(d.aj_table.rows) if r['number']=='TEST-AJ-미검수')
                        d.aj_table.table.setCurrentCell(index,0);d.aj_evidence.click();wait(lambda:not d.busy)
                        body=d.child_dialog.browser.toPlainText()
                        check('1O' in body and '연결 당시' in body and '실제 이동 확인 미확인' in body,'unreviewed linked OCR remains visible without actual approval')
                        capture(d.child_dialog,'aj-unreviewed');d.child_dialog.reject();app.processEvents()
                        d.ab.setCurrentIndex(d.ab.findData('actual'));d.query.click();wait(lambda:not d.busy)
                        check(d.aj_unknown.isEnabled(),'actual movement missing dates retain explicit route')
                        d.resize(640,480);app.processEvents();capture(d,'small')
                        for b in (d.scope_button,d.close_button):check(d.rect().contains(QRect(b.mapTo(d,QPoint()),b.size())),'small window fixed action accessible')
                        check(s.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB13 current format')
                        check(logical(s)==before,'view selection scopes and previews never change any DB table')
                    except Exception as exc:
                        errors.append(type(exc).__name__+': '+str(exc))
                        if d:capture(d,'failure')
                    finally:
                        if d:
                            if d.child_dialog:d.child_dialog.reject()
                            d.reject();wait(lambda:not d.busy)
                QTimer.singleShot(0,visit);w.monthly_closing_action.trigger();check(w.closing_dialog is None,'owned report window normal cleanup')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc));capture(c.host,'host-failure')
            finally:
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='MonthlyQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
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
            check(read(paths['shipping'],Spec('2026-11-01','2026-11-30'))['token']==expected['token'],'actual restored monthly values and all exception rows match')
            with closing(ShippingStore(paths['shipping'])) as s:check(logical(s)==expected['logical'],'actual restored complete DB and originals match')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed'] else 1
