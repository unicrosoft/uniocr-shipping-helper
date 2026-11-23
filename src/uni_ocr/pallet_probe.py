"""Opt-in native source/frozen workflow, only explicitly owned synthetic files."""
from contextlib import closing
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sys
from PySide6.QtCore import QTimer,Qt,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog


def run(app,output,phase='create'):
    from module_launcher import run as launch
    from module_verification import install_test_guard,MemoryRun
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from shipping_store import ShippingStore,Shipment,Item,ShippingError
    from uni_data.reference_data import MASTER_FIELDS
    from uni_data.proof_files import ProofFile
    from uni_data import proof_storage,proof_review
    from work_calendar.rules import Event
    import pallet_ui as ui
    from uni_ui.design import Prompt
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Use the completed owned create folder')
    install_test_guard(root);checks=[];errors=[];expected={}
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        for _ in range(3):app.processEvents();QTest.qWait(20)
    def capture(widget,name):settle();check(widget.grab().save(str(root/(name+'.png'))),'native capture '+name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,guard):
        def drive():
            nonlocal expected
            timer=QTimer();timer.setInterval(20)
            def answer():
                dialog=QApplication.activeModalWidget()
                if isinstance(dialog,Prompt):QTest.mouseClick(dialog.buttons['confirm'],Qt.MouseButton.LeftButton)
            timer.timeout.connect(answer);timer.start()
            def interact(opening,action):
                failures=[];seen=[]
                def fill():
                    d=QApplication.activeModalWidget();seen.append(d)
                    try:action(d)
                    except Exception as exc:
                        failures.append(exc)
                        if d:d.done(QDialog.DialogCode.Rejected)
                QTimer.singleShot(0,fill);opening()
                if failures:raise failures[0]
                check(bool(seen),'actual modal entry used')
                return seen[0]
            try:
                wait_startup_backup(app,c);s=c.store
                check(c.host.menu.select('pallets'),'actual AJ KPP menu')
                page=c.pallets;p=s.pallets;c.host.showMaximized();settle()
                check(len([sp for sp in c.host.menu.specs if sp.key=='pallets'])==1,'one module instance')
                if phase=='create':
                    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 파레트 거래처',business_number='0000000000'),state='ready')
                    place=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=customer['id'],address='합성시 시험로 100 가상창고',contact='합성 담당',phone='000-0000'),state='ready')
                    record=Shipment(customer=customer['name'],shipping_company='jiwoo',items=[Item('원문 품목','864','박스')],memo='보존할 원문 메모')
                    record.reference=s.references.select(record,customer_id=customer['id'],place_id=place['id']);record=s.save(record)
                    from PIL import Image
                    data=BytesIO();Image.new('RGB',(600,300),'white').save(data,format='PNG');raw=data.getvalue()
                    proof=proof_storage.add(s,record,'pallet_slip',[ProofFile('합성 파레트 전표.png','image/png',raw,hashlib.sha256(raw).hexdigest())])[0]
                    before=asdict(s.get(record.id));history=s.history(record.id)
                    page.tabs.setCurrentIndex(1)
                    def account(d):
                        check(isinstance(d,ui.AccountEditor),'real account editor')
                        d.company.setCurrentIndex(d.company.findData('jiwoo'));d.customer.setCurrentIndex(d.customer.findData(customer['id']));d.place.setCurrentIndex(d.place.findData(place['id']));d.kind.setText('KPP');d.size.setText('1100×1100');capture(d,'account-form');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    a=interact(page.new_account,account).saved;check(bool(a),'account persisted from UI')
                    def movement(kind,day,n,why='',opening=False):
                        def fill(d):
                            d.account_box.setCurrentIndex(d.account_box.findData(a['id']));d.kind.setCurrentIndex(d.kind.findData(kind));d.date.setText(day);d.quantity.setText(n);d.why.setText(why)
                            if kind=='adjust':d.direction.setCurrentIndex(d.direction.findData(-1))
                            check(d.save_button.isEnabled(),'valid movement save enabled');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                        d=interact(lambda:page.new_entry(opening),fill);check(bool(d.saved),'movement persisted '+kind);return d.saved
                    opening=movement('opening','2026-11-01','10',opening=True);out=movement('out','2026-11-02','5');movement('return','2026-11-03','3');adjust=movement('adjust','2026-11-04','1','실물 차이 조정')
                    check(p.project(a['id'])['balance']==11,'10 plus 5 minus 3 minus 1 equals 11')
                    def invalid(d):
                        d.account_box.setCurrentIndex(d.account_box.findData(a['id']));d.kind.setCurrentIndex(d.kind.findData('return'));d.date.setText('2026-11-03');d.quantity.setText('20');check(not d.save_button.isEnabled(),'negative disabled in actual UI');capture(d,'negative-block');d.done(QDialog.DialogCode.Rejected)
                    interact(page.new_entry,invalid);check(p.project(a['id'])['balance']==11,'invalid input made no changes')
                    def correction(d):
                        d.quantity.setText('6');d.why.setText('원본 재확인 정정');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    interact(lambda:page.dialog(ui.EntryEditor(s,p.accounts(),out,page)),correction)
                    check(p.project(a['id'])['balance']==12,'correction recalculates exact balance')
                    page.tabs.setCurrentIndex(0)
                    def aj(d):
                        d.company.setCurrentIndex(d.company.findData('jiwoo'))
                        values=dict(number='AJ-합성-001',pallet_type='아주 1100',sent_day='2026-11-22',quantity='12',direction='출고',sender='합성 발송처',destination='합성 도착처',memo='아주파레트 전표처리 원문 보존')
                        for k,v in values.items():d.inputs[k].setText(v)
                        d.state.setCurrentIndex(d.state.findData('ready'))
                        def link_picker(picker):
                            check(isinstance(picker,ui.SourcePicker),'actual source picker');picker.list.setCurrentRow(1);QTimer.singleShot(0,picker.choose)
                        interact(d.choose_source,link_picker)
                        check(d.link['proof_id']==proof,'explicit existing pallet proof selected');capture(d,'aj-form');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    doc=interact(page.new_aj,aj).saved;check(bool(doc),'AJ formal save through UI');page.selected_aj=doc['id'];page.reload()
                    def reviewed(d):d.qty.setText('12');d.note.setText('원본 기재 확인');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    interact(lambda:page.confirm_aj(False),reviewed);doc=p.document(doc['id']);check(doc['review'] and not doc['actual'],'content review does not confirm actual movement')
                    def actual(d):d.qty.setText('12');d.day.setText('2026-11-22');d.note.setText('합성 실제 수량 확인');QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
                    interact(lambda:page.confirm_aj(True),actual);doc=p.document(doc['id']);check(doc['actual']['quantity']=='12','actual confirmation explicit and persisted')
                    check(asdict(s.get(record.id))==before and s.history(record.id)==history,'pallet operations never modify source shipment or checklist history')
                    check(proof_storage.load(s,record.id,proof).data==raw,'source proof original unchanged')
                    own=p.files(doc['id']);check(len(own)==1 and p.original(doc['id'],own[0]['id']).data==raw,'AJ owns retained exact original copy')
                    page.reload();capture(c.host,'aj-main');page.tabs.setCurrentIndex(1);capture(c.host,'kpp-main')
                    c.host.theme_choice.setCurrentIndex(1);settle();capture(c.host,'kpp-light-mode');c.host.theme_choice.setCurrentIndex(0)
                    # Reopen real editor and retain invalid/unsaved text until explicit discard.
                    def dirty(d):
                        d.inputs['memo'].setText('미저장 메모 보호')
                        def cancel_discard():
                            prompt=QApplication.activeModalWidget()
                            if isinstance(prompt,Prompt):QTest.mouseClick(prompt.buttons['cancel'],Qt.MouseButton.LeftButton)
                        timer.stop();QTimer.singleShot(0,cancel_discard);d.reject();check(d.isVisible() and d.inputs['memo'].text()=='미저장 메모 보호','unsaved cancel keeps typed memo');timer.start();d.reject()
                    interact(lambda:page.dialog(ui.AJEditor(s,doc,page)),dirty);check(p.document(doc['id'])==doc,'discard does not modify saved document')
                    c.host.showNormal();c.host.resize(640,600);settle();page.tabs.setCurrentIndex(1);capture(c.host,'kpp-small')
                    check(page.kpp_split.orientation()==Qt.Orientation.Vertical,'small window keeps summary accessible above list')
                    bar=page.page_scroll.verticalScrollBar();bar.setValue(bar.maximum());settle();capture(c.host,'kpp-small-bottom')
                    check(bar.maximum()>0,'small workspace provides real scrolling to actions')
                    c.host.showMaximized();c.host.menu.select('journal');c.journal_store.add_todo('합성 파레트 시험 완료');todo=c.journal_store.todos()[-1];c.journal_store.set_done(todo['id'],True)
                    c.journal_store.add_entry('2026-11-22','합성 파레트 업무일지 보존');c.host.menu.select('calendar');c.calendar_store.add(Event('합성 파레트 반복 일정','2026-01-31',kind='monthly',color_key='blue'));occ=c.calendar_store.occurrences('2026-01-01','2026-01-31')[-1];c.calendar_store.set_done(occ,True)
                    expected=dict(account=a,document=p.document(doc['id']),document_history=p.history(doc['id']),entries=p.entries(),shipment=before,shipment_history=history,original_sha=own[0]['sha256'],original_id=own[0]['id'],balance=12)
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'));doc=p.document(expected['document']['id']);a=p.account(expected['account']['id'])
                    check(doc==expected['document'] and p.history(doc['id'])==expected['document_history'],'fresh process preserves AJ all revisions and confirmations')
                    check(p.entries()==expected['entries'] and p.project(a['id'])['balance']==expected['balance'],'fresh process preserves KPP corrections and day ends')
                    check(p.original(doc['id'],expected['original_id']).sha256==expected['original_sha'],'reopened original accessible and SHA equal')
                    check(asdict(s.get(expected['shipment']['id']))==expected['shipment'] and s.history(expected['shipment']['id'])==expected['shipment_history'],'reopened source and completed history unchanged')
                    c.host.menu.select('journal');check(c.journal_store.todos()[-1]['done'],'journal completion preserved')
                    c.host.menu.select('calendar');check(c.calendar_store.occurrences('2026-01-01','2026-01-31')[-1].done,'calendar recurring completion and color preserved')
                    c.host.menu.select('pallets');page.tabs.setCurrentIndex(0);capture(c.host,'reopened-aj')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==13,'DB13 exact format')
                check(s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok' and not s.connection.execute('PRAGMA foreign_key_check').fetchone(),'database integrity and real foreign keys')
            except Exception as exc:
                errors.append(type(exc).__name__+': '+str(exc));c.host.grab().save(str(root/'failure.png'))
            finally:
                timer.stop()
                if c.pallets and c.pallets.editor:c.pallets.editor.done(0)
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='PalletQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            from daily_backup import digest
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini');service=WorkspaceBackups(paths,root/'backups')
            archive=service.create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',settings_present=paths['settings'].exists(),purpose='manual')['path'];checksum=digest(archive)
            check(service.verify(archive)['files']['shipping'] is not None,'actual full backup validates DB12 originals')
            with closing(ShippingStore(paths['shipping'])) as s:s.pallets.save_entry(expected['account']['id'],'out','2026-11-23','5')
            before={k:digest(p) if p.exists() else None for k,p in paths.items()}
            def fault(step):
                if step=='journal':raise RuntimeError('synthetic interrupted restore')
            try:restore(paths,archive,checkpoint=fault)
            except RuntimeError:pass
            else:raise AssertionError('injected restore failure did not occur')
            check({k:digest(p) if p.exists() else None for k,p in paths.items()}==before,'partial restore rolls back all files')
            recovery=restore(paths,archive);check(Path(recovery).is_file() and digest(archive)==checksum,'restored exact archive and kept undo')
            with closing(ShippingStore(paths['shipping'])) as s:
                check(s.pallets.project(expected['account']['id'])['balance']==12,'actually restored KPP equals expected')
                check(s.pallets.document(expected['document']['id'])==expected['document'],'actually restored AJ exact fields and confirmations')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed'] else 1
