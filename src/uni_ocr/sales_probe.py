"""Opt-in real source/frozen sales lifecycle, wholly isolated synthetic profiles."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sys
from PySide6.QtCore import QTimer,Qt,QDate,QPoint,QRect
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
    from uni_data import shipment_calculation as calc,proof_storage
    from uni_data.proof_files import ProofFile
    from uni_data.evidence import PageEvidence,SourceEvidence,RequestPacket
    from uni_data.request_storage import RegistrationEvidence
    from uni_data.classification_contracts import Classification
    from uniocr import Word
    from work_calendar.rules import Event
    from uni_ui.design import Prompt
    import sales_ui as ui
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not(root/'expected.json').is_file():raise ValueError('Use completed owned create folder')
    install_test_guard(root);checks=[];errors=[];expected={}
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        for _ in range(3):app.processEvents();QTest.qWait(20)
    def capture(w,name):settle();check(w.grab().save(str(root/(name+'.png'))),'native capture '+name)
    def contained(w,child):return w.rect().contains(QRect(child.mapTo(w,QPoint()),child.size()))
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    def observe(c,guard):
        def drive():
            nonlocal expected
            timer=QTimer();timer.setInterval(20);choice=['confirm']
            def answer():
                d=QApplication.activeModalWidget()
                if isinstance(d,Prompt):QTest.mouseClick(d.buttons[choice[0]],Qt.MouseButton.LeftButton)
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
                check(bool(seen),'actual modal path used');return seen[0]
            try:
                wait_startup_backup(app,c);s=c.store;check(c.host.menu.select('sales'),'actual sales module menu')
                page=c.sales;c.host.showMaximized();settle();check(len([p for p in c.host.menu.specs if p.key=='sales'])==1,'one sales page')
                if phase=='create':
                    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 판매 거래처',business_number='0000000000'),state='ready')
                    r=Shipment(customer=customer['name'],shipping_company='jiwoo',loading_date='2026-11-24',unloading_date='2026-11-25',items=[Item('합성 종이컵','65','박스','6.5온스','원문 품목 비고'),Item('합성 소주컵','2','박스')],memo='원출고 메모 보존')
                    r.reference=s.references.select(r,customer_id=customer['id']);lines=[]
                    for n,item in enumerate(r.items):
                        l=calc.new_line(item);calc.confirm(l,customer['id'],dict(unit_price='14000'if n==0 else'1000',manual_amount='900000'if n==0 else'',manual_confirm=True,note='당시 수기 금액 보존'),customer={k:customer[k]for k in calc.CUSTOMER});lines.append(l)
                    r.calculation=dict(version=1,lines=lines,plan=None)
                    from PIL import Image
                    out=BytesIO();Image.new('RGB',(200,120),'white').save(out,format='PNG');raw=out.getvalue();sha=hashlib.sha256(raw).hexdigest()
                    original=Word('1O',((1.,1.),(50.,1.),(50.,25.),(1.,25.)),0,0,.7);current=Word('10',original.polygon,0,0,.95)
                    packet=RequestPacket((SourceEvidence(uuid4().hex,'합성 요청서.png','image/png',raw,sha,(PageEvidence(0,200,120,0,raw,(current,),(original,)),)),),{'engine':'synthetic','offline':True})
                    r=s.register_request(r,RegistrationEvidence(packet,Classification(r,{},[]).evidence()),automatic=False)
                    proof=proof_storage.add(s,r,'receipt',[ProofFile('합성 증빙.png','image/png',raw,sha)])[0]
                    before=asdict(s.get(r.id));history=s.history(r.id);archive=s.request_evidence(r.id)
                    picker=ui.SourcePicker(s,page);picker.show();settle();check(picker.list.currentRow()==-1 and not picker.take.isEnabled(),'candidate no automatic selection');picker.list.setCurrentCell(0,0);QTest.mouseClick(picker.take,Qt.MouseButton.LeftButton);check(bool(picker.selected),'whole shipment explicitly selected')
                    def draft(d):
                        check(isinstance(d,ui.SalesEditor)and len(d.inputs)==2,'actual editor all items')
                        check(not d.known.isChecked()and not d.confirm_button.isEnabled(),'manual sales date remains unknown')
                        d.memo.setPlainText('미저장 메모 보호');choice[0]='cancel';d.reject();choice[0]='confirm';check(d.isVisible()and d.memo.toPlainText()=='미저장 메모 보호','dirty close continues editing')
                        capture(d,'sales-date-needed');QTest.mouseClick(d.draft_button,Qt.MouseButton.LeftButton)
                    d=interact(lambda:page.open_editor(None,picker.selected),draft);saved=d.saved;check(bool(saved)and not saved['value']['day'],'draft persisted with unknown date')
                    def confirm_sale(d):
                        d.known.setChecked(True);d.day.setDate(QDate(2026,11,22));check(d.confirm_button.isEnabled(),'required reviewed values enable confirm');capture(d,'sales-review')
                        for control in(d.confirm_button,d.draft_button):check(contained(d,control),'fixed action visible')
                        QTest.mouseClick(d.confirm_button,Qt.MouseButton.LeftButton)
                    saved=interact(lambda:page.open_editor(saved),confirm_sale).saved;check(saved['value']['lines'][0]['final']=='900000'and saved['value']['lines'][0]['calculated']=='910000','manual amount distinct from exact calculation')
                    page.all_days.setChecked(True);page.reload();page.list.setCurrentCell(0,0);check(page.selected==saved['id'],'saved record explicitly selected');check(page.list.columnWidth(2)>=144,'customer column keeps readable minimum width');capture(c.host,'sales-daily')
                    page.page_scroll.ensureWidgetVisible(page.list);settle();capture(c.host,'sales-rows-at-scale');page.page_scroll.verticalScrollBar().setValue(0)
                    def correction(d):
                        d.inputs[0]['manual_amount'].setText('800000');d.why.setText('합성 수기 금액 정정');QTest.mouseClick(d.confirm_button,Qt.MouseButton.LeftButton)
                    saved=interact(page.edit_current,correction).saved;check(saved['id']==s.sales.linked(r.id)['id']and saved['revision']==3,'correction same lifecycle full history')
                    saved=s.sales.cancel(saved['id'],saved['revision'],'합성 취소 후 다시 확인');page.reload();page.list.setCurrentCell(0,0);check(page.edit.text()=='다시 검수','cancelled record direct re-review entry')
                    def reopen(d):
                        d.why.setText('현재 출고 비교 후 재확정');check(not d.confirm_button.isEnabled(),'reconfirmation requires direct comparison');d.recheck();check(d.confirm_button.isEnabled(),'explicit comparison enables reconfirm');QTest.mouseClick(d.confirm_button,Qt.MouseButton.LeftButton)
                    saved=interact(page.edit_current,reopen).saved;check(saved['revision']==5 and saved['value']['state']=='confirmed','same cancelled record reconfirmed')
                    check([h['action']for h in s.sales.history(saved['id'])]==['검수 사본 저장','판매 확정','정정','취소','재확정'],'all immutable lifecycle actions retained')
                    check(asdict(s.get(r.id))==before and s.history(r.id)==history and s.request_evidence(r.id)==archive,'sales never changes shipping original OCR history or tasks')
                    page.reload();page.list.setCurrentCell(0,0)
                    for index,name in [(0,'dark-shell'),(1,'light-shell')]:c.host.theme_choice.setCurrentIndex(index);settle();capture(c.host,'sales-'+name)
                    c.host.showNormal();area=c.host.screen().availableGeometry();c.host.resize(min(640,area.width()-48),min(600,area.height()-48));settle();capture(c.host,'sales-small');bar=page.page_scroll.verticalScrollBar();bar.setValue(bar.maximum());settle();check(bar.maximum()>0,'small page has reachable scrolling');check(page.list.columnWidth(2)>=144,'small customer column never collapses');capture(c.host,'sales-small-bottom')
                    def small(d):
                        settle();check(contained(d,d.confirm_button)and contained(d,d.draft_button),'small editor actions inside');capture(d,'sales-small-editor');d.done(0)
                    interact(page.edit_current,small)
                    c.host.showMaximized();c.host.menu.select('journal');c.journal_store.add_todo('판매 합성 검사 완료');todo=c.journal_store.todos()[-1];c.journal_store.set_done(todo['id'],True);c.journal_store.add_entry('2026-11-22','판매 이력 합성 일지')
                    c.host.menu.select('calendar');c.calendar_store.add(Event('합성 매월 판매 확인','2026-01-31',kind='monthly',color_key='purple'));occ=c.calendar_store.occurrences('2026-02-28','2026-02-28')[-1];c.calendar_store.set_done(occ,True)
                    expected=dict(sale=saved,sales_history=s.sales.history(saved['id']),shipment=before,shipment_history=history,original_sha=sha,proof=proof,summary=s.sales.summary())
                    (root/'expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf-8')
                else:
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'));saved=s.sales.get(expected['sale']['id'])
                    check(saved==expected['sale']and s.sales.history(saved['id'])==expected['sales_history'],'fresh process preserves every sales revision and manual amount')
                    check(s.sales.summary()==expected['summary'],'fresh process exact company tax totals')
                    check(asdict(s.get(expected['shipment']['id']))==expected['shipment']and s.history(expected['shipment']['id'])==expected['shipment_history'],'fresh process original shipment and history unchanged')
                    packet=s.request_evidence(expected['shipment']['id'])['packet'];check(hashlib.sha256(packet.sources[0].data).hexdigest()==expected['original_sha'],'request original accessible after restore restart')
                    check(packet.sources[0].pages[0].original_words[0].text=='1O'and packet.sources[0].pages[0].words[0].text=='10','raw OCR and corrected result preserved independently')
                    c.host.menu.select('journal');check(c.journal_store.todos()[-1]['done'],'journal done preserved')
                    c.host.menu.select('calendar');occ=c.calendar_store.occurrences('2026-02-28','2026-02-28')[-1];check(occ.done and occ.event.color_key=='purple','recurrence completion and color preserved')
                    c.host.menu.select('sales');page.all_days.setChecked(True);page.reload();page.list.setCurrentCell(0,0);capture(c.host,'sales-reopened')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==12,'DB12 exact format')
                check(s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'and not s.connection.execute('PRAGMA foreign_key_check').fetchone(),'integrity and foreign keys')
            except Exception as exc:
                errors.append(type(exc).__name__+': '+str(exc));c.host.grab().save(str(root/'failure.png'))
            finally:
                timer.stop()
                if c.sales and c.sales.active_dialog:c.sales.active_dialog.done(0)
                from work_calendar.probe import finish_verification
                finish_verification(app,c,dict(errors=errors))
        QTimer.singleShot(0,drive)
    code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'shipping.sqlite3',journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='SalesQA-'+uuid4().hex,startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if code==0 and not errors and phase=='create':
        try:
            from workspace_backup.format import targets
            from workspace_backup.service import WorkspaceBackups
            from workspace_backup.restore import restore
            from daily_backup import digest
            paths=targets(root/'shipping.sqlite3',root/'journal.sqlite3',root/'calendar.sqlite3',root/'settings.ini');service=WorkspaceBackups(paths,root/'backups')
            point=service.create(paths['settings'].read_bytes()if paths['settings'].exists()else b'',settings_present=paths['settings'].exists(),purpose='manual')['path'];checksum=digest(point);check(service.verify(point)['files']['shipping']is not None,'full archive integrity verified')
            with closing(ShippingStore(paths['shipping']))as s:s.sales.cancel(expected['sale']['id'],expected['sale']['revision'],'복원 전 합성 취소')
            before={k:digest(p)if p.exists()else None for k,p in paths.items()}
            def fault(step):
                if step=='journal':raise RuntimeError('synthetic interrupted multi-module restore')
            try:restore(paths,point,checkpoint=fault)
            except RuntimeError:pass
            else:raise AssertionError('restore fault did not occur')
            check({k:digest(p)if p.exists()else None for k,p in paths.items()}==before,'partial restore rolls all files back')
            undo=restore(paths,point);check(Path(undo).is_file()and digest(point)==checksum,'actual restore preserves archive and undo')
            with closing(ShippingStore(paths['shipping']))as s:check(s.sales.get(expected['sale']['id'])==expected['sale']and s.sales.history(expected['sale']['id'])==expected['sales_history'],'actual restored sales and all history match')
        except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
    result=dict(passed=code==0 and not errors and bool(checks),phase=phase,frozen=bool(getattr(sys,'frozen',False)),qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=checks,errors=errors,synthetic_only=True,business_database_used=False,offline=True)
    (root/(phase+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');return 0 if result['passed']else 1
