"""Opt-in product UI / restore / fresh-process probe; synthetic paths only."""
from pathlib import Path
from contextlib import closing
from uuid import uuid4
import json,os,sys
from PySide6.QtCore import QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog


def run(app,output,phase='create'):
    from module_launcher import run as launch
    from module_verification import install_test_guard,MemoryRun
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from shipping_store import ShippingStore
    from uni_data.reference_data import MASTER_FIELDS
    from uni_ui.design import Prompt
    from work_calendar.rules import Event
    import kpp_movement_ui as ui
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Use an owned completed create folder')
    install_test_guard(root);checks=[];errors=[];expected={}
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        app.processEvents();QTest.qWait(40);app.processEvents()
    def capture(w,name):settle();check(w.grab().save(str(root/(name+'.png'))),'actual capture '+name)
    class Guard:
        def __init__(self,*a):pass
        def enter(self,**kw):return True
        def attach(self,*a):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,g):
        def drive():
            nonlocal expected
            timer=QTimer();timer.setInterval(20)
            def answer():
                d=QApplication.activeModalWidget()
                if isinstance(d,Prompt):QTest.mouseClick(d.buttons['confirm'],Qt.MouseButton.LeftButton)
            timer.timeout.connect(answer);timer.start()
            def interact(opening,action):
                failed=[];seen=[]
                def fill():
                    d=QApplication.activeModalWidget();seen.append(d)
                    try:action(d)
                    except Exception as exc:
                        failed.append(exc)
                        if d:d.done(0)
                QTimer.singleShot(0,fill);opening()
                if failed:raise failed[0]
                check(bool(seen),'actual modal used');return seen[0]
            try:
                wait_startup_backup(app,c);s=c.store
                check(c.host.menu.select('pallets'),'actual KPP menu opens');page=c.pallets.movements;c.pallets.tabs.setCurrentIndex(1);c.host.showMaximized();settle()
                if phase=='create':
                    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 출납 고객',business_number='0000000000'),state='ready')
                    place=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=customer['id'],address='합성 시험로 123',contact='합성 담당',phone='000-0000'),state='ready')
                    def first(d):
                        d.company.setCurrentIndex(d.company.findData('jiwoo'));d.customer.setCurrentIndex(d.customer.findData(customer['id']));d.place.setCurrentIndex(d.place.findData(place['id']))
                        d.pallet_kind.setText('KPP');d.size.setText('1100');d.quantity.setText('2');d.memo.setPlainText('합성 출고 메모\n원문 그대로');capture(d,'movement-form');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    a=interact(page.new,first).saved;check(bool(a),'explicit outgoing save persists')
                    def edit(d):
                        d.quantity.setText('3');d.why.setText('합성 수량 정정');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    a=interact(page.edit,edit).saved;check(a['revision']==2,'correction preserves earlier revision')
                    v=dict(a['value'],kind='return',quantity='20',memo='출고보다 많은 회수도 출납 기록만 보존');b=s.movements.save(v);page.reload()
                    check(not s.pallets.accounts() and not s.pallets.entries(),'no account opening balance or legacy entry generated')
                    check(page.table.rowCount()==2,'outgoing and return visible')
                    def dirty(d):
                        d.memo.setPlainText('미저장 입력 보호');timer.stop()
                        def keep():
                            p=QApplication.activeModalWidget()
                            if isinstance(p,Prompt):QTest.mouseClick(p.buttons['cancel'],Qt.MouseButton.LeftButton)
                        QTimer.singleShot(0,keep);d.reject();check(d.isVisible() and d.memo.toPlainText()=='미저장 입력 보호','discard cancel preserves memo');timer.start();d.reject()
                    interact(page.edit,dirty)
                    page.table.setCurrentCell(next(i for i,r in enumerate(page.rows) if r['id']==b['id']),0)
                    def cancel(d):
                        d.note.setText('합성 회수 기록 취소');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    interact(page.cancel,cancel);b=s.movements.get(b['id'])
                    check(b['state']=='cancelled' and len(s.movements.history(b['id']))==2,'explicit cancel preserves row and history')
                    c.host.menu.select('journal');c.journal_store.add_todo('합성 출납 확인');c.journal_store.add_entry('2026-11-23','합성 출납 보존')
                    c.host.menu.select('calendar');c.calendar_store.add(Event('합성 회수 확인','2026-01-31',kind='monthly',color_key='blue'));occ=c.calendar_store.occurrences('2026-01-01','2026-01-31')[-1];c.calendar_store.set_done(occ,True)
                    c.host.menu.select('pallets');c.pallets.tabs.setCurrentIndex(1)
                    expected=dict(out=a,returns=b,out_history=s.movements.history(a['id']))
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(s.movements.get(expected['out']['id'])==expected['out'],'new process exact outgoing')
                    check(s.movements.history(expected['out']['id'])==expected['out_history'],'new process immutable correction history')
                    check(s.movements.get(expected['returns']['id'])==expected['returns'],'restored cancelled return survives restart')
                    check(not s.pallets.accounts() and not s.pallets.entries(),'restart did not create hidden account')
                capture(c.host,'kpp-movements-main-'+phase)
                c.host.theme_choice.setCurrentIndex(1);settle();capture(c.host,'kpp-movements-light-'+phase);c.host.theme_choice.setCurrentIndex(0)
                c.host.showNormal();c.host.resize(640,600);settle();capture(c.host,'kpp-movements-small-'+phase)
                bar=c.pallets.page_scroll.verticalScrollBar();bar.setValue(bar.maximum());settle();capture(c.host,'kpp-movements-small-bottom-'+phase)
                check(page.edit_button.height()>=40 and page.cancel_button.height()>=40,'readable actions remain accessible by scroll')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB13 with journal1 calendar2 unchanged')
            except Exception as exc:
                errors.append(type(exc).__name__+': '+str(exc))
                import traceback
                (root/(phase+'-error.txt')).write_text(traceback.format_exc(),encoding='utf-8')
            finally:
                timer.stop()
                if c.pallets and c.pallets.movements.editor:c.pallets.movements.editor.done(0)
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='MovementQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if phase=='create' and code==0 and not errors:
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            from daily_backup import digest
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini');service=WorkspaceBackups(paths,root/'backups')
            archive=service.create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path'];checksum=digest(archive)
            check(service.verify(archive)['files']['shipping'] is not None,'actual full backup validated')
            with closing(ShippingStore(paths['shipping'])) as s:
                a=expected['out'];s.movements.save(a['value'],identifier=a['id'],revision=a['revision'],why='복원 전 합성 취소',cancel=True)
            before={k:digest(p) if p.exists() else None for k,p in paths.items()}
            def fault(step):
                if step=='journal':raise RuntimeError('synthetic restore fault')
            try:restore(paths,archive,checkpoint=fault)
            except RuntimeError:pass
            else:raise AssertionError('fault did not occur')
            check(before=={k:digest(p) if p.exists() else None for k,p in paths.items()},'partial restore returns all modules')
            undo=restore(paths,archive);check(Path(undo).is_file() and digest(archive)==checksum,'actual restore keeps undo and archive')
            with closing(ShippingStore(paths['shipping'])) as s:
                check(s.movements.get(expected['out']['id'])==expected['out'],'actual restored values match')
                check(s.movements.history(expected['out']['id'])==expected['out_history'],'actual restored history matches')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed'] else 1
