"""Opt-in full EXE inquiry-layout QA, isolated synthetic storage and real OCR."""
from dataclasses import asdict
from pathlib import Path
from uuid import uuid4
import json,os,sys,time
from PySide6.QtCore import QTimer,QPoint,QRect,QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QMessageBox


def run(app,output,mode,phase='create'):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from input_probe import wait_startup_backup
    from request_review import RequestReview,RecognitionDialog
    from request_document import SourceInput
    from review_workspace_probe import packet_digest
    from shipping_store import Shipment,Item
    root=Path(output).resolve()
    if phase=='create':root.mkdir(parents=True,exist_ok=False)
    elif not (root/'expected.json').is_file():raise ValueError('Missing synthetic QA marker')
    checks=[];errors=[];observations=[];constraints=[];dialogs=[]
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside trial folder')
    sys.addaudithook(audit)
    def check(ok,name):
        checks.append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def settle():
        end=time.monotonic()+.10
        while time.monotonic()<end:app.processEvents();time.sleep(.005)
    def inside(parent,control):return parent.rect().contains(QRect(control.mapTo(parent,QPoint()),control.size()))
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
    def observe(composition,guard):
        def drive():
            try:
                wait_startup_backup(app,composition)
                owner=composition.shipping;w=owner.workspace;store=composition.store;host=composition.host
                composition.reveal_shipping();settle()
                if phase=='reopen':
                    expected=json.loads((root/'expected.json').read_text(encoding='utf-8'))
                    check(expected['synthetic_only'] is True,'synthetic marker verified')
                    record=store.get(expected['record']['id']);archive=store.request_evidence(record.id)
                    check(asdict(record)==expected['record'],'fresh process preserves full reviewed shipment and timestamps')
                    check(packet_digest(archive['packet'])==expected['packet_digest'],'fresh process preserves original bytes OCR words coordinates and confidence')
                    check(archive['classification']==expected['classification'],'fresh process preserves initial automatic classification')
                    w.show_inquiry('all');w.search.setText(record.customer);w.refresh_search();settle()
                    check(w.selected_id==record.id and w.search_review_button.isEnabled(),'fresh process reaches saved request from inquiry footer')
                else:
                    from PIL import Image,ImageDraw,ImageFont
                    lines=['출고요청서','거래처: 합성 조회 검수','수신인: 합성 수신인','상차일: 2034-06-21 11:00',
                        '상차지: 충북 음성군 합성로 1','하차일: 2034-06-22','하차지: 서울 합성로 2','도착요청시간: 오전 중',
                        '품목: 합성컵가 수량: 12 단위: 박스','품목: 합성컵나 수량: 7 단위: 박스','특이사항: 합성 원문 그대로 보관']
                    image=Image.new('RGB',(1800,1400),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
                    for i,text in enumerate(lines):draw.text((60,45+i*110),text,fill='black',font=font)
                    path=root/'synthetic-request.png';image.save(path)
                    recognition=RecognitionDialog((SourceInput(path=str(path)),),owner);dialogs.append(recognition)
                    check(bool(recognition.exec()) and recognition.packet is not None,'existing offline mobile OCR reads synthetic request')
                    packet=recognition.packet;recognition.deleteLater();dialogs.remove(recognition);settle()
                    from request_split import classify_many,registration_evidence
                    drafts=classify_many(packet,store.dictionary_entries());check(len(drafts)==1,'synthetic request has one shipping row')
                    draft=drafts[0]
                    check([(''.join(i.name.split()),i.quantity,i.unit) for i in draft.record.items]==[('합성컵가','12','박스'),('합성컵나','7','박스')],
                          'actual OCR item quantity linkage without manual correction')
                    check((draft.record.loading_date,draft.record.loading_time,draft.record.unloading_date)==('2034-06-21','11:00','2034-06-22'),
                          'actual OCR date and loading clock linkage without manual correction')
                    draft.record.shipping_company='jiwoo'  # Explicit synthetic company choice, never OCR inference.
                    record=store.register_request(draft.record,registration_evidence(packet,draft),automatic=True)
                    check(store.intake(record.id)['state']=='unreviewed','existing automatic intake preserves unreviewed state')
                    for i in range(102):store.save(Shipment(customer=f'합성 조회 페이지 {i:03}',shipping_company='jiwoo',loading_date='2034-06-21',items=[Item('합성 품목','1','박스')]))
                    originals={r['id']:asdict(store.get(r['id'])) for r in store.list()}
                    w.show_inquiry('all');settle();check(w.inquiry.count==103 and len(w.rows)==100,'inquiry retains 100-record page and full 103-record count')
                    w.inquiry.next.click();settle();check(len(w.rows)==3 and w.inquiry.count==103,'next page retains remaining three records without duplication')
                    w.inquiry.previous.click();settle()
                    w.search.setText(record.customer);w.refresh_search();settle()
                    check(w.selected_id==record.id and w.search_review_button.isEnabled(),'selected source request has fixed review entry')
                area=host.screen().availableGeometry()
                for theme in (('dark','light') if mode=='menu' else ('default',)):
                    if mode=='menu':host.theme_choice.setCurrentIndex(host.theme_choice.findData(theme))
                    host.resize(min(1880,area.width()-32),min(990,area.height()-48));settle()
                    if app.platformName()=='windows':
                        frame=host.frameGeometry();host.move(area.x()+max(0,(area.width()-frame.width())//2),area.y()+max(0,(area.height()-frame.height())//2));settle()
                        check(area.contains(host.frameGeometry()),theme+': host fits native desktop')
                    height=w.detail.viewport().height();observations.append(dict(theme=theme,logical_size=[host.width(),host.height()],detail_height=height,dpr=host.devicePixelRatioF()))
                    if height<190:constraints.append(dict(theme=theme,detail_height=height,target=190,status='space_constrained'))
                    check(height>=120,theme+': detail is usable rather than an almost empty strip')
                    check(inside(w,w.search_review_button) and inside(w,w.search_edit_button),theme+': fixed footer actions fully inside workspace')
                    detail=w.detail;scroll=detail.verticalScrollBar().value();selected=w.selected_id;changes=store.connection.total_changes
                    w.inquiry.conditions_button.click();settle();dialog=w.inquiry.dialog
                    check(w.inquiry.active_dialog is QApplication.activeModalWidget(),theme+': actual condition entry opens owned window-modal dialog')
                    check(w.detail is detail and detail.viewport().height()==height,theme+': opening conditions preserves detail object and height')
                    check(w.selected_id==selected and detail.verticalScrollBar().value()==scroll,theme+': opening conditions preserves selection and scroll')
                    check(inside(dialog,w.inquiry.close_button),theme+': condition close button remains inside dialog')
                    check(dialog.frameGeometry().height()<=area.height(),theme+': condition dialog fits desktop height')
                    check(host.grab().save(str(root/(theme+'-conditions-host.png'))),theme+': host capture')
                    check(dialog.grab().save(str(root/(theme+'-conditions.png'))),theme+': condition capture')
                    if phase=='create':
                        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai'));settle()
                        check(w.inquiry.count==0 and not w.selected_id,theme+': filter applies immediately while condition window owns modality')
                        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('jiwoo'));settle()
                        check(w.selected_id==record.id and w.inquiry.count==1,theme+': restore filter reaches same source request')
                        w.inquiry.period.setCurrentIndex(w.inquiry.period.findData('custom'))
                        w.inquiry.start.setDate(QDate(2034,6,21));w.inquiry.end.setDate(QDate(2034,6,21));settle()
                        check(w.inquiry.count==1 and '2034-06-21' in w.inquiry.summary.toolTip(),theme+': applied date range appears in complete summary')
                        w.unreviewed_only.setChecked(True);settle();check(w.inquiry.count==1,theme+': existing unreviewed filter finds original intake')
                        w.unreviewed_only.setChecked(False);w.inquiry.period.setCurrentIndex(w.inquiry.period.findData('all'));settle()
                    w.inquiry.close_button.click();settle()
                    check(w.inquiry.active_dialog is None and store.connection.total_changes==changes,theme+': closing conditions keeps choices without saving shipment data')
                    check(w.detail is detail and detail.viewport().height()==height,theme+': closing conditions preserves detail size')
                    check(host.grab().save(str(root/(theme+'-inquiry.png'))),theme+': unobstructed inquiry capture')
                if phase=='create':
                    check({r['id']:asdict(store.get(r['id'])) for r in store.list()}==originals,'all query actions preserve every source shipment field and history timestamps')
                # Exercise the actual footer signal -> existing controller -> modal RequestReview.
                handled=[];callback_errors=[];timer=QTimer();timer.setInterval(20)
                def inspect_review():
                    d=owner.request_dialog
                    if not isinstance(d,RequestReview):return
                    timer.stop();handled.append(True)
                    try:
                        archive=store.request_evidence(record.id);before=packet_digest(archive['packet'])
                        check(d.inputs['customer'].text()==record.customer,'footer opens existing source review for the selected shipment')
                        if phase=='create':
                            d.memo.setPlainText('합성 조회 검수 미저장 메모')
                            cancel=QTimer();cancel.setInterval(10)
                            def cancel_question():
                                box=app.activeModalWidget()
                                if isinstance(box,QMessageBox) and box.button(QMessageBox.StandardButton.Cancel):box.button(QMessageBox.StandardButton.Cancel).click()
                            cancel.timeout.connect(cancel_question);cancel.start()
                            try:d.reject()
                            finally:cancel.stop()
                            check(d.isVisible() and d.memo.toPlainText()=='합성 조회 검수 미저장 메모','Cancel close preserves actual review unsaved input')
                            check(store.get(record.id).memo==record.memo,'unsaved review never writes to storage')
                            d.inputs['recipient'].setText('조회 검수 후 합성 수신인')
                            check(d.grab().save(str(root/'footer-review.png')),'actual footer review capture')
                            d.save_button.click();settle()
                            saved=store.get(record.id);source=store.request_evidence(record.id)
                            check(saved.memo=='합성 조회 검수 미저장 메모' and saved.recipient=='조회 검수 후 합성 수신인','existing explicit review save persists manual changes')
                            check(packet_digest(source['packet'])==before,'review save preserves full original OCR packet')
                            check(all(t.state=='pending' for t in saved.tasks),'review never auto-completes checklist')
                            (root/'expected.json').write_text(json.dumps(dict(synthetic_only=True,record=asdict(saved),packet_digest=before,classification=source['classification']),ensure_ascii=False,indent=2),encoding='utf-8')
                        else:
                            check(d.memo.toPlainText()==record.memo and d.inputs['recipient'].text()==record.recipient,'fresh process source review restores stored manual input')
                            check(d.grab().save(str(root/'reopened-review.png')),'fresh process review capture');d.reject()
                    except Exception as exc:callback_errors.append(type(exc).__name__+': '+str(exc));d.done(0)
                timer.timeout.connect(inspect_review);timer.start()
                try:w.search_review_button.click()
                finally:timer.stop()
                check(bool(handled) and not callback_errors,'footer controller workflow completed: '+'; '.join(callback_errors))
                check(store.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok','synthetic DB integrity remains ok')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'shipping format remains 9')
            except Exception as exc:errors.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in dialogs:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
                if composition.shipping.workspace.inquiry.active_dialog:composition.shipping.workspace.inquiry.dialog.reject()
                app.clipboard().clear();settle();composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',namespace='InquiryQA-'+uuid4().hex,
        startup_manager=WindowsStartup(backend=MemoryRun()),enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    report=dict(passed=code==0 and not errors,phase=phase,mode=mode,frozen=bool(getattr(sys,'frozen',False)),
        synthetic_only=True,production_database_used=False,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),
        checks=checks,errors=errors,observations=observations,constraints=constraints)
    (root/('result.json' if phase=='create' else 'reopen-result.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
