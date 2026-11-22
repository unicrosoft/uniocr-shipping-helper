"""Opt-in actual integrated editor/backup workflow; owned synthetic workspace only."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4
import json,os,sys
from PySide6.QtCore import QTimer,QPoint,QRect
from PySide6.QtWidgets import QApplication,QDialog


def run(app,output,phase='create'):
    from module_launcher import run as launch
    from module_verification import install_test_guard,MemoryRun
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from shipping_store import ShippingStore,Shipment,Item
    from uni_data.catalog_data import PRODUCT_FIELDS,PRICE_FIELDS
    from uni_data.reference_data import MASTER_FIELDS
    from uni_data import shipment_calculation as calc
    from shipment_calculation_ui import ProductPicker,PriceComparison
    from work_calendar.rules import Event
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Reopen requires completed owned trial')
    install_test_guard(root);checks=[];errors=[];expected={}
    def check(value,name):
        checks.append(dict(name=name,passed=bool(value)))
        if not value:raise AssertionError(name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,guard):
        def drive():
            try:
                wait_startup_backup(app,c);c.host.menu.select('shipping');w=c.shipping.workspace;s=c.store
                def edit(record,action):
                    failures=[]
                    def interact():
                        e=w.editor
                        try:
                            e.tabs.setCurrentIndex(1);app.processEvents();action(e)
                        except Exception as exc:
                            failures.append(exc);e.done(QDialog.DialogCode.Rejected)
                    QTimer.singleShot(0,interact);w.open_editor(record)
                    if failures:raise failures[0]
                if phase=='create':
                    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 출고 고객',business_number='0000000000'),state='ready')
                    products=[];prices=[]
                    for name,loading,amount in [('합성 종이컵 A','40','15000'),('합성 상조용품 B','80','8000')]:
                        p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name=name,spec='합성 규격',unit='박스',loading=loading),state='ready');products.append(p)
                        prices.append(s.catalog.save('prices',dict(customer_id=customer['id'],product_id=p['id'],amount=amount,tax='unknown',note='합성 근거'),state='ready',expected=(1,1)))
                    record=Shipment(customer=customer['name'],shipping_company='jiwoo',items=[Item('원래 품목 A','65','박스'),Item('원래 품목 B','80','박스')],special='합성 원문 · 파레트 전표처리 필요')
                    record.reference=s.references.select(record,customer_id=customer['id'])
                    def create(e):
                        panel=e.calculation_panel
                        for index,p in enumerate(products):
                            e.items.setCurrentCell(index,0)
                            def choose():
                                d=QApplication.activeModalWidget()
                                try:
                                    check(isinstance(d,ProductPicker) and not d.apply_button.isEnabled(),'product picker has no automatic selection')
                                    r=next(n for n,b in enumerate(d.filtered) if b['product']['id']==p['id'])
                                    d.list.setCurrentCell(r,0);app.processEvents()
                                    rect=d.list.visualItemRect(d.list.currentItem());point=d.list.viewport().mapTo(d.body_scroll.widget(),rect.center())
                                    d.body_scroll.ensureVisible(point.x(),point.y(),0,rect.height()//2+4);app.processEvents()
                                    shown=QRect(d.list.viewport().mapTo(d.body_scroll.viewport(),rect.topLeft()),rect.size()).intersected(d.body_scroll.viewport().rect())
                                    check(d.height()<=d.screen().availableGeometry().height()-24,'product picker fits screen height')
                                    check(shown.height()>=rect.height(),'product candidate row reachable at actual scale')
                                    check(d.apply_button.mapTo(d,QPoint(0,0)).y()+d.apply_button.height()<=d.height(),'product selection action remains inside client')
                                    d.grab().save(str(root/('product-picker-'+str(index)+'.png')));d.apply_button.click()
                                except Exception as exc:errors.append(str(exc));d.reject()
                            QTimer.singleShot(0,choose);panel.choose()
                            check(not s.list(),'product candidate does not save shipment')
                            panel.confirm_button.click()
                        check(calc.summary(e.value().calculation,customer['id'])['groups']=={'unknown':'1615000'},'confirmed products calculate exact shipment total')
                        check(not s.list(),'row confirmation is separate from final save')
                        app.processEvents()
                        if panel.compact_scroll is not None:
                            view=e.items;rect=view.visualItemRect(view.currentItem())
                            center=view.viewport().mapTo(panel.compact_scroll.widget(),rect.center())
                            panel.compact_scroll.ensureVisible(center.x(),center.y(),0,rect.height()//2+4);app.processEvents()
                            visible=QRect(view.viewport().mapTo(panel.compact_scroll.viewport(),rect.topLeft()),rect.size()).intersected(panel.compact_scroll.viewport().rect())
                            check(visible.height()>=rect.height(),'selected item row reachable through compact page scroll')
                            e.grab().save(str(root/'compact-selected-row.png'))
                            panel.compact_scroll.ensureWidgetVisible(panel.confirm_button);app.processEvents()
                        (root/'editor-geometry.json').write_text(json.dumps(dict(height=e.height(),available=e.screen().availableGeometry().height(),minimum=e.minimumHeight(),layout_min=e.layout().minimumSize().height(),tabs_min=e.tabs.minimumSizeHint().height(),compact=panel.compact_scroll is not None),indent=2),encoding='utf-8')
                        check(e.height()<=e.screen().availableGeometry().height()-24,'editor fits available screen height')
                        check(0<=panel.confirm_button.mapTo(e,QPoint(0,0)).y() and panel.confirm_button.mapTo(e,QPoint(0,0)).y()+panel.confirm_button.height()<=e.height(),'row confirmation reachable in actual editor viewport')
                        check(e.save_button.mapTo(e,QPoint(0,0)).y()+e.save_button.height()<=e.height(),'final save stays inside client')
                        check(panel.confirm_button.isVisible() and e.items.viewport().height()>=e.items.rowHeight(0),'row confirmation and at least one item row visible')
                        e.grab().save(str(root/'calculation-editor.png'));e.save_button.click();check(e.saved is not None,'real editor saves DB10 snapshot')
                        expected['id']=e.saved.id
                    edit(record,create);record=s.get(expected['id']);original=asdict(record);history=s.history(record.id)
                    v=prices[0];s.catalog.save('prices',{f:v[f] for f in PRICE_FIELDS}|dict(amount='20000'),identifier=v['id'],revision=1,state='ready',expected=(1,1))
                    check(asdict(s.get(record.id))==original and s.history(record.id)==history,'current price change leaves old shipment and history intact')
                    def manual(e):
                        panel=e.calculation_panel;e.items.setCurrentCell(0,0)
                        check(panel.unit_price.text()=='15000','editor reads frozen price instead of current 20000')
                        d=PriceComparison(panel);d.show();app.processEvents();d.grab().save(str(root/'price-comparison.png'));d.reject()
                        panel.unit_price.setText('14000');panel.amount.setText('900000');panel.note.setText('합성 수기 정정');panel.manual.setChecked(True);panel.confirm_button.click()
                        e.save_button.click();check(e.saved.calculation['lines'][0]['applied']['final']=='900000','manual amount is separately saved')
                    edit(record,manual)
                    def changed(e):
                        panel=e.calculation_panel;e.items.item(0,1).setText('70')
                        check(panel.amount.text()=='900000' and '계산 확인' in panel.status.text(),'quantity edit retains manual amount and requests recheck')
                        old=deepcopy(panel.current()['applied']);check(old['signature']['quantity']=='65','old calculation basis remains auditable')
                        panel.confirm_button.click();app.processEvents()
                        (root/'panel-geometry.json').write_text(json.dumps(dict(viewport=panel.body_scroll.viewport().width(),body=panel.body_scroll.widget().width(),horizontal_max=panel.body_scroll.horizontalScrollBar().maximum(),horizontal_value=panel.body_scroll.horizontalScrollBar().value(),source_x=panel.source.mapTo(panel.body_scroll.viewport(),QPoint(0,0)).x(),source_width=panel.source.width(),proposal_height=panel.proposal.height(),proposal_hint=panel.proposal.sizeHint().height()),indent=2),encoding='utf-8')
                        e.grab().save(str(root/'manual-reconfirmed.png'));e.save_button.click()
                        check(e.saved.calculation['lines'][0]['applied']['calculated']=='980000' and e.saved.calculation['lines'][0]['applied']['final']=='900000','explicit reconfirm updates calculation without overwriting manual amount')
                    edit(s.get(record.id),changed)
                    record=s.get(record.id);check(all(t.state=='pending' for t in record.tasks),'calculation never completes dispatch delivery or proof checklist')
                    c.host.menu.select('journal');c.journal_store.add_todo('합성 완료 보존');c.journal_store.set_done(c.journal_store.todos()[-1]['id'],True)
                    c.journal_store.add_entry('2026-11-22','합성 출고 계산 검증 기록')
                    c.host.menu.select('calendar');c.calendar_store.add(Event('합성 반복 완료 보존','2026-01-31',kind='monthly',color_key='blue'))
                    occurrence=c.calendar_store.occurrences('2026-01-01','2026-01-31')[-1];c.calendar_store.set_done(occurrence,True)
                    expected.update(record=asdict(record),history=s.history(record.id),current_prices=s.catalog.list('prices'))
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                else:
                    e=json.loads((root/'expected.json').read_text(encoding='utf-8'));record=s.get(e['id'])
                    check(asdict(record)==e['record'],'fresh EXE process reads exact shipment snapshot')
                    check(s.history(record.id)==e['history'],'fresh process preserves original and calculation history')
                    check(s.catalog.list('prices')==e['current_prices'],'current price and historical applied price remain distinct')
                    def reopen(editor):
                        panel=editor.calculation_panel
                        check(panel.unit_price.text()=='14000' and panel.amount.text()=='900000','reopened editor retains manual unit and final amount')
                        check(editor.initial==asdict(editor.value()),'opening editor creates no unsaved calculation edits')
                        editor.grab().save(str(root/'reopened-editor.png'));editor.reject()
                    edit(record,reopen)
                    c.host.menu.select('journal');check(c.journal_store.todos()[-1]['done']==1,'journal completion persists through restore and restart')
                    c.host.menu.select('calendar');check(c.calendar_store.occurrences('2026-01-01','2026-01-31')[-1].done,'calendar occurrence completion and color survive')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==12,'shipping DB12')
                check(s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not s.connection.execute('PRAGMA foreign_key_check').fetchall(),'SQLite integrity and foreign keys')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',
                journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='CalculationQA-'+uuid4().hex,
                startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            from daily_backup import digest
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini')
            service=WorkspaceBackups(paths,root/'backups');point=service.create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path'];checksum=digest(point)
            check(service.verify(point)['files']['shipping'] is not None,'full backup validates DB10')
            with closing(ShippingStore(paths['shipping'])) as s:
                r=s.get(expected['id']);r.memo='복원 전 시험 변경';s.save(r)
            before={k:digest(p) if p.exists() else None for k,p in paths.items()}
            def fault(step):
                if step=='journal':raise RuntimeError('synthetic interrupted restore')
            try:restore(paths,point,checkpoint=fault)
            except RuntimeError:pass
            else:raise AssertionError('restore failure injection was not triggered')
            check({k:digest(p) if p.exists() else None for k,p in paths.items()}==before,'partial restore failure rolls back every module')
            recovery=restore(paths,point);check(Path(recovery).is_file() and digest(point)==checksum,'restore preserves original archive and undo point')
            with closing(ShippingStore(paths['shipping'])) as s:
                check(asdict(s.get(expected['id']))==expected['record'],'actual restored shipment equals frozen expected record')
                check(s.history(expected['id'])==expected['history'],'actual restored history equals expected history')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
