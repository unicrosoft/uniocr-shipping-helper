"""Explicit synthetic source/frozen reference workflow. Never discovers user data."""
from pathlib import Path
from contextlib import closing
from uuid import uuid4
import json
import os
import sys
from PySide6.QtCore import QTimer, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent, QPalette
from PySide6.QtWidgets import QApplication, QDialog


def run(app, output, phase='create'):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from shipping_store import ShippingStore, Shipment
    from shipping_ui import ShipmentEditor
    from reference_selection import PlacePicker
    from uni_ui.design import Prompt
    from uni_data.reference_data import MASTER_FIELDS, company_label
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Missing owned synthetic marker')
    checks=[];errors=[];dialogs=[]
    def audit(event,args):
        if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto'):
            raise PermissionError('Reference QA is offline')
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Database outside owned trial')
    sys.addaudithook(audit)
    def check(condition,name):
        checks.append(dict(name=name,passed=bool(condition)))
        if not condition:raise AssertionError(name)
    def wheel(control):
        window=control.window().windowHandle()
        point=control.mapToGlobal(control.rect().center())
        event=QWheelEvent(QPointF(window.mapFromGlobal(point)),QPointF(point),QPoint(),QPoint(0,-120),
                          Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
        QApplication.sendEvent(window,event);app.processEvents()
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class MemoryRun:
        value=None
        def read(self):return self.value
        def write(self,value):self.value=value
    def observe(c,guard):
        def drive():
            try:
                wait_startup_backup(app,c)
                check(c.host.menu.select('reference'),'reference menu selection')
                page=c.reference;store=c.store
                c.host.resize(1920,1009);app.processEvents()
                check(page is not None and c.host.menu.current_key=='reference','real module connected once')
                if phase=='create':
                    before=store.connection.serialize();initial=page.kind.currentIndex()
                    page.query.setFocus();app.processEvents();wheel(page.kind)
                    check(page.kind.currentIndex()==initial,'hover wheel keeps actual reference filter unchanged')
                    page.kind.setFocus(Qt.FocusReason.TabFocusReason);app.processEvents();wheel(page.kind)
                    check(page.kind.currentIndex()!=initial,'selected reference filter accepts wheel')
                    changed=page.kind.currentIndex();page.query.setFocus();app.processEvents();wheel(page.kind)
                    check(page.kind.currentIndex()==changed and store.connection.serialize()==before,'leaving input blocks wheel without saving data')
                    page.kind.setCurrentIndex(initial)
                    def register(kind,values,*,state='ready'):
                        page.kind.setCurrentIndex(page.kind.findData(kind))
                        def fill():
                            try:
                                d=page.editor
                                check(d is not None,'real '+kind+' editor')
                                for key,value in values.items():
                                    if key=='customer_id':d.inputs[key].setCurrentIndex(d.inputs[key].findData(value))
                                    else:d.inputs[key].setText(value)
                                check(not d.state.isEnabled() and d.state.currentData()==state,'reference save state follows required input')
                                if kind=='customers':
                                    check(all('*' in d.field_labels[k].text() and '#B42318' in d.field_labels[k].text() for k in ('name','business_number')),'customer required labels have red stars')
                                    app.processEvents()
                                    check(d.field_labels['name'].palette().color(QPalette.ColorRole.WindowText).name()=='#182230' and d.inputs['name'].palette().color(QPalette.ColorRole.Text).name()=='#182230','actual workspace customer form keeps readable light text')
                                    check(d.screen().availableGeometry().contains(d.frameGeometry()) and d.rect().contains(d.save_button.geometry().translated(d.save_button.parentWidget().mapTo(d,QPoint()))),'customer form and fixed save fit actual screen')
                                    check(d.grab().save(str(root/('customer-'+state+'.png'))),'actual customer '+state+' form captured')
                                else:
                                    check(all('#B42318' in d.field_labels[k].text() for k in d.required_fields),'all required reference captions use red stars')
                                    app.processEvents();check(d.grab().save(str(root/(kind+'-'+state+'.png'))),'actual '+kind+' form captured')
                                if kind=='customers' and state=='draft':check('같은 사업자번호' in d.duplicate_notice.text(),'live duplicate warning before draft save')
                                d.save_button.click()
                                if d.saved is None:
                                    errors.append('Form save failed: '+d.notice.text());d.done(QDialog.DialogCode.Rejected)
                            except Exception as exc:
                                errors.append(type(exc).__name__+': '+str(exc))
                                if page.editor:page.editor.done(QDialog.DialogCode.Rejected)
                        QTimer.singleShot(0,fill);page.edit()
                        rows=store.references.list(kind)
                        check(any(all(r[k]==v for k,v in values.items()) for r in rows),'persisted '+kind+' form values')
                        return next(r for r in rows if all(r[k]==v for k,v in values.items()))
                    company=register('companies',dict(name='합성 추가 업체',display_name='합성 출고회사',business_number='0000000000'))
                    customer=register('customers',dict(name='합성 연결 거래처',business_number='1111111111'))
                    place=register('places',dict(customer_id=customer['id'],name='',address='합성시 시험로 20',contact='합성 담당',phone='010-0000-0000'))
                    draft=register('customers',dict(name='',memo='합성 임시 거래처',business_number=customer['business_number']),state='draft')
                    check(draft['state']=='draft','duplicate retained as draft without merge')
                    check('사업자번호 중복' in page.table.item(page.table.currentRow(),1).text(),'duplicate visible in customer list')
                    page.grab().save(str(root/'reference-duplicates.png'))
                    page.kind.setCurrentIndex(page.kind.findData('places'))
                    app.processEvents();page.grab().save(str(root/'reference-master.png'))
                    check(c.shipping.workspace.inquiry.company.findData(company['id'])>=0,'company inquiry choices refreshed')
                    editor=ShipmentEditor(store,Shipment(customer='입력 전',shipping_company=company['id']),c.shipping.workspace)
                    dialogs.append(editor);editor.resize(1000,850);editor.show();app.processEvents()
                    picker=PlacePicker(editor);dialogs.append(picker);picker.show()
                    picker.customer.setCurrentIndex(picker.customer.findData(customer['id']))
                    check(picker.place.currentData() is None,'no automatic first place')
                    picker.place.setCurrentIndex(picker.place.findData(place['id']))
                    check(picker.place.currentText()==place['address'] and '납품 장소: '+place['address'] in picker.preview.text(),'nameless place uses exact address')
                    def accept_prompt():
                        prompt=QApplication.activeModalWidget()
                        if isinstance(prompt,Prompt):prompt.buttons['confirm'].click()
                        else:errors.append('Apply confirmation not found');picker.done(QDialog.DialogCode.Rejected)
                    QTimer.singleShot(0,accept_prompt);picker.apply.click()
                    check(not store.list(),'Apply did not save shipment')
                    editor.reference_phone.setText('010-1111-1111')
                    editor.inputs['recipient'].setText('합성 수신인 별개')
                    app.processEvents();editor.grab().save(str(root/'shipment-reference.png'))
                    editor.save_button.click();record=editor.saved
                    check(record is not None,'explicit shipment save')
                    check(record.reference['customer_id']==customer['id'] and record.reference['place_id']==place['id'],'permanent IDs saved')
                    check(record.reference['phone']=='010-1111-1111' and record.reference['selected_phone']=='010-0000-0000','shipment override separate from source')
                    check(record.recipient=='합성 수신인 별개','receiver kept separate')
                    values={k:place[k] for k in MASTER_FIELDS['places']};values['phone']='010-2222-2222'
                    store.references.save('places',values,identifier=place['id'],revision=place['revision'])
                    check(store.get(record.id).reference['phone']=='010-1111-1111','master edit never propagates')
                    (root/'expected.json').write_text(json.dumps(dict(shipment=record.id,company=company['id'],customer=customer['id'],place=place['id'],draft=draft['id']),ensure_ascii=False),encoding='utf-8')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'));record=store.get(expected['shipment'])
                    check(record.shipping_company==expected['company'] and company_label(record)=='합성 출고회사','new company snapshot after reopen')
                    check(record.reference['customer_id']==expected['customer'] and record.reference['place_id']==expected['place'],'IDs after reopen')
                    check(record.reference['phone']=='010-1111-1111','contact override after reopen')
                    check(store.references.get('places',expected['place'])['phone']=='010-2222-2222','current master separate after reopen')
                    check(record.memo=='','frozen restore returned original shipment')
                    check(store.references.get('customers',expected['draft'])['state']=='draft','duplicate draft preserved after restore and reopen')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB12')
                check(store.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','database integrity')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                app.processEvents();c.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='ReferenceQA-'+uuid4().hex,
        startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini')
            point=WorkspaceBackups(paths,root/'full-backups').create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path']
            with closing(ShippingStore(paths['shipping'])) as s:
                expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                record=s.get(expected['shipment']);record.memo='합성 복원 전 변경';s.save(record)
            recovery=restore(paths,point)
            check(Path(recovery).is_file(),'restore-before recovery point exists')
            with closing(ShippingStore(paths['shipping'])) as s:
                record=s.get(expected['shipment'])
                check(record.memo=='' and record.reference['phone']=='010-1111-1111','closed frozen API restore preserved shipment reference')
                check(s.references.get('places',expected['place'])['phone']=='010-2222-2222','closed frozen API restore preserved master')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors,phase=phase,frozen=bool(getattr(sys,'frozen',False)),
                synthetic_only=True,business_database_used=False,checks=checks,errors=errors)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
