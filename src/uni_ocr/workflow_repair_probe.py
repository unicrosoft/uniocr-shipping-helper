"""Opt-in one-shipment source/frozen workflow; synthetic data, no business DB.

Uses ordinary calendar buttons and nested modal owners. Every completion remains explicit.
"""
import sys
from pathlib import Path
import json,time,hashlib,os
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox,QFileDialog,QDialogButtonBox,QScrollArea
from core import install_offline_guard
install_offline_guard()
from module_launcher import run as launch
from hotkey_settings import HotkeySettings
from windows_startup import WindowsStartup
from shipping_store import ShippingStore,Shipment
from shipping_ui import ShipmentEditor
from jl_ui import CompanySelection,RequestDialog
from proof_ui import ProofDialog
from proof_review_ui import ProofReviewDialog
import jl_storage
from uni_data import proof_review,proof_storage,delivery_storage



def run(app,output,mode):
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    report=dict(passed=False,version='Workdori 0.2.12 / Shipping 3.47',mode=mode,frozen=bool(getattr(sys,'frozen',False)),
        business_database_used=False,offline=True,product_code_modified_by_probe=False,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),
        checks=[],errors=[],screens=[],actions=[],observations=[],file_picker='test path supplied to existing picker boundary')

    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('DB outside owned QA directory')
    sys.addaudithook(audit)
    def check(ok,name):
        report['checks'].append(dict(name=name,passed=bool(ok)))
        if not ok:raise AssertionError(name)
    def wait(predicate,name,seconds=60):
        until=time.monotonic()+seconds
        while time.monotonic()<until:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise AssertionError('Timeout: '+name)
    def settle():
        for _ in range(3):app.processEvents();QTest.qWait(40)
    def click(control):
        check(control.isEnabled(),'enabled: '+(control.accessibleName() or control.text()))
        window=control.window()
        if isinstance(window,RequestDialog) and window.compact_button.isVisible():
            target=('input' if window.input_pane.isAncestorOf(control) else 'review' if window.preview_pane.isAncestorOf(control) else None)
            if target and window.compact_page!=target:
                report['actions'].append(window.compact_button.text())
                QTest.mouseClick(window.compact_button,Qt.MouseButton.LeftButton);settle()
        ancestor=control.parentWidget()
        while ancestor is not None:
            if isinstance(ancestor,QScrollArea):ancestor.ensureWidgetVisible(control,0,8);settle()
            ancestor=ancestor.parentWidget()
        check(control.isVisible() and not control.visibleRegion().isEmpty(),'visible: '+(control.accessibleName() or control.text()))
        report['actions'].append(control.accessibleName() or control.text())
        QTest.mouseClick(control,Qt.MouseButton.LeftButton);settle()
    def shot(widget,name):
        settle();path=root/(name+'.png')
        check(widget.grab().save(str(path)),'screen: '+name)
        report['screens'].append(str(path))
    @contextmanager
    def answer(value):
        timer=QTimer();timer.setInterval(15)
        def tick():
            box=QApplication.activeModalWidget()
            if isinstance(box,QMessageBox) and box.button(value):QTest.mouseClick(box.button(value),Qt.MouseButton.LeftButton)
        timer.timeout.connect(tick);timer.start()
        try:yield
        finally:timer.stop()
    @contextmanager
    def modal(cls,action):
        timer=QTimer();timer.setInterval(20);seen=[];errors=[]
        def tick():
            dialog=QApplication.activeModalWidget()
            if not isinstance(dialog,cls):return
            timer.stop();seen.append(dialog)
            try:action(dialog)
            except Exception as exc:
                errors.append(exc)
                if isinstance(dialog,RequestDialog):dialog.done(0)
                else:
                    if hasattr(dialog,'note'):dialog.note.clear()
                    dialog.reject()
        timer.timeout.connect(tick);timer.start()
        try:
            yield
            if errors:raise errors[0]
            check(bool(seen),'opened: '+cls.__name__)
        finally:timer.stop()
    def write(widget,value):
        window=widget.window()
        if isinstance(window,RequestDialog) and window.compact_button.isVisible() and window.compact_page!='input':click(window.compact_button)
        ancestor=widget.parentWidget()
        while ancestor is not None:
            if isinstance(ancestor,QScrollArea):ancestor.ensureWidgetVisible(widget,0,8)
            ancestor=ancestor.parentWidget()
        settle()
        widget.setFocus();widget.selectAll();QTest.keyClicks(widget,value) if value.isascii() else widget.setText(value)

    def document(name,lines):
        image=Image.new('RGB',(1900,1900),'white');draw=ImageDraw.Draw(image)
        font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',42)
        for i,line in enumerate(lines):draw.text((70,45+i*118),line,font=font,fill='black')
        path=root/name;image.save(path);return path
    request=document('synthetic-request.png',[
        '출고요청','거래처: 통합시험상사','수신인: 합성담당자','요청일: 2026-11-12',
        '상차일: 2026-11-12 11:00','하차일: 2026-11-12 15:00','상차지: 충북 음성군 대소읍 시험로 123',
        '하차지: 경기도 가상시 시험로 456','차량: 용차 1톤 카고','품목: 종이컵 수량: 24 단위: 박스',
        '특이사항: 지게차 상차 / 수작업 하차 / 도착 전 연락','파레트 적재 후 전표 전달'])
    request_bytes=request.read_bytes();keep={}
    report['synthetic_request_sha256']=hashlib.sha256(request_bytes).hexdigest()

    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class MemoryRun:
        def read(self):return None
        def write(self,_):raise AssertionError('Startup settings write')

    def observe(composition,guard):
        def drive():
            try:
                host=composition.host;store=composition.store;ocr=composition.ocr;w=composition.shipping.workspace
                w.clock=lambda:datetime(2026,11,12,10)
                untouched=store.save(Shipment(customer='미변경 비교용 합성 출고',shipping_company='jiwoo',request_date='2026-11-12'))
                untouched_before=asdict(untouched)
                composition.reveal_ocr();check(ocr.ocr_page.isVisible(),'open actual OCR page')
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(request),'')):click(ocr.open_button)
                wait(lambda:not ocr.busy,'request OCR')
                check(bool(ocr.view.words),'local OCR words available')
                words=tuple(ocr.original_words)
                shot(host,'01-ocr')
                def companies(dialog):
                    check(all(c.currentData()=='' for c in dialog.choices),'company never guessed')
                    for c in dialog.choices:c.setCurrentIndex(c.findData('jiwoo'))
                    shot(dialog,'02-company-choice')
                    click(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok))
                with modal(CompanySelection,companies):click(composition.register_current)
                check(composition.shipping.isVisible(),'registration returns to shipping tab')
                check(len(store.list())==2,'one request creates one shipment')
                record=store.get(w.selected_id);keep['id']=record.id
                report['classified']={k:getattr(record,k) for k in ('customer','loading_place','unloading_place','loading_date','loading_time','unloading_date','unloading_time','vehicle','arrival_request','special')}
                report['classified']['items']=[asdict(i) for i in record.items]
                report['automatic_field_gaps']={k:getattr(record,k) for k in ('loading_date','loading_time','unloading_date','unloading_time','arrival_request','vehicle') if not getattr(record,k)}
                report['special_continuation_preserved']='파레트 적재 후 전표 전달' in record.special
                check(store.intake(record.id)['state']=='unreviewed','OCR registration remains unreviewed')
                archive=store.request_evidence(record.id)
                check(archive['packet'].sources[0].data==request_bytes,'archived request bytes unchanged')
                shot(host,'03-registered')
                check((record.loading_date,record.loading_time,record.unloading_date,record.unloading_time)==('2026-11-12','11:00','2026-11-12','15:00'),'schedules classified without manual repair')
                check(record.transport=='hired' and record.vehicle=='용차 1톤 카고','literal vehicle condition and transport classified without manual repair')
                check(record.arrival_request=='','scheduled unloading time never creates an arrival request')
                check('\n파레트 적재 후 전표 전달' in record.special,'special continuation classified without manual repair')
                check(len(record.items)==1 and (record.items[0].name,record.items[0].quantity,record.items[0].unit)==('종이컵','24','박스'),'OCR item and quantity connected without manual repair')
                report['manual_corrections']={}
                report['manual_inputs']=['출고 회사','배차 수단','하차지 연락처','시험 요청 운임','결제 조건','요청 파레트 조건','파레트 실제 출고 있음','배송 확인','증빙 내용 확인','업무 완료']
                def edit(dialog):
                    check((dialog.loading.value(),dialog.loading.time_value(),dialog.unloading.value(),dialog.unloading.time_value())==('2026-11-12','11:00','2026-11-12','15:00'),'editor shows automatically connected schedules')
                    dialog.dispatch_method.setCurrentIndex(dialog.dispatch_method.findData('jl'))
                    shot(dialog,'04-edit')
                    click(dialog.save_button)
                    check(dialog.saved is not None,'explicit dispatch method saved without schedule repair')
                with modal(ShipmentEditor,edit):click(w.edit_button)
                record=store.get(keep['id']);tasks={t.title:t.id for t in record.tasks};keep['tasks']=tasks
                check(len(tasks)==5,'five default tasks retained')
                original_special=record.special
                # Complete independent sharing/quantity tasks through their existing row controls.
                for title in ('출고요청서 공유','물품 및 수량 확인'):
                    row=w.detail.task_rows[tasks[title]];w.detail.ensureWidgetVisible(row);settle()
                    QTest.mouseClick(row,Qt.MouseButton.LeftButton,pos=QPoint(45,row.height()//2));settle()
                    check(next(t for t in store.get(record.id).tasks if t.title==title).state=='done','saved: '+title)
                def jl(dialog):
                    report['jl_initial_empty']=[k for k,c in dialog.inputs.items() if not c.text().strip()]
                    check(dialog.inputs['boxes'].text()=='24','JL boxes populated from OCR shipment')
                    for k,v in dict(destination_phone='010-0000-0000',reference_fare='120000',payment='착불',pallet_kind='AJ',pallet_quantity='1',pallet_specification='1100x1100').items():write(dialog.inputs[k],v)
                    click(dialog.generate_button);click(dialog.save_button)
                    generated=dialog.body.toPlainText();keep['generated']=generated
                    shot(dialog,'05-jl-generated')
                    dialog.version.setCurrentIndex(1);dialog.body.appendPlainText('합성 시험 전달: 도착 전 담당자 연락')
                    click(dialog.manual_save_button);keep['manual']=dialog.body.toPlainText()
                    with answer(QMessageBox.StandardButton.Yes):click(dialog.recheck_button)
                    click(dialog.copy_button);wait(lambda:not dialog.pending,'JL exact clipboard copy')
                    check(app.clipboard().text()==keep['manual'],'exact manual request copied')
                    check(jl_storage.dispatch_task(store.get(record.id)).state=='done','copy success records dispatch receipt')
                    check(jl_storage.read(store,record.id)[0].body==generated,'manual copy preserves generated version')
                    check(not delivery_storage.read(store,record.id)['completed_at'],'copy never marks delivery complete')
                    shot(dialog,'06-jl-copied')
                    dialog.reject()
                w.detail.ensureWidgetVisible(w.detail.jl_button);settle()
                with modal(RequestDialog,jl):click(w.detail.jl_button)
                check(tuple(ocr.original_words)==words,'OCR tab original unchanged by shipment/JL edits')
                check(store.get(record.id).special==original_special,'special text preserved')
                with answer(QMessageBox.StandardButton.Yes):
                    w.detail.ensureWidgetVisible(w.detail.delivery_button);click(w.detail.delivery_button)
                check(bool(delivery_storage.read(store,record.id)['completed_at']),'explicit delivery completion saved')
                check(proof_review.summaries(store)[record.id]['warning'],'missing proof warning after delivery')
                shot(host,'07-delivered-missing-proof')

                def evidence(category,title,kind,source):
                    def manager(dialog):
                        check(dialog.category==category,'correct proof family: '+category)
                        if category=='slip':
                            dialog.pallet.setCurrentIndex(dialog.pallet.findData('yes'));click(dialog.pallet_save)
                        click(dialog.complete_button)
                        check(next(t for t in store.get(record.id).tasks if t.id==tasks[title]).state=='pending','missing original blocks '+title)
                        check(bool(dialog.error.text()),'missing proof gives reason: '+title)
                        dialog.kind.setCurrentIndex(dialog.kind.findData(kind))
                        with patch.object(QFileDialog,'getOpenFileNames',return_value=([str(source)],'')):click(dialog.add_button)
                        wait(lambda:not dialog.ocr.running,'proof OCR '+category)
                        check(len(dialog.rows)==1,'one attached original: '+category)
                        identifier=dialog.rows[0]['id'];keep[category]=identifier
                        data=proof_review.read(store,record.id,identifier)
                        check(data['state']=='ready' and bool(data['raw']),'actual proof OCR: '+category)
                        check(next(t for t in store.get(record.id).tasks if t.id==tasks[title]).state=='pending','OCR does not complete '+title)
                        report['comparison_'+category]=data['comparison']
                        if category=='slip':
                            candidates={f['field']:f for f in data['comparison']['fields']}
                            check(candidates['파레트 규격']['actual']=='1100x1100' and candidates['파레트 수량']['actual']=='1','short pallet specification and count extracted')
                            check(all(candidates[k]['state']=='확인 필요' and not candidates[k]['expected'] for k in ('파레트 종류','파레트 규격','파레트 수량')),'pallet candidates never become confirmed shipment facts')
                        shot(dialog,'08-'+category+'-attached')
                        def review(box):
                            check(bool(box.raw.toPlainText()) and bool(box.view.words),'original and raw visible: '+category)
                            box.note.setPlainText('합성 자료 원본 대조 후 명시적 확인 시험')
                            # Verify unsaved-note protection while leaving each action separate.
                            with answer(QMessageBox.StandardButton.Cancel):box.reject()
                            check(box.isVisible() and bool(box.note.toPlainText()),'unsaved note protected: '+category)
                            shot(box,'09-'+category+'-review')
                            with answer(QMessageBox.StandardButton.Yes):click(box.confirm_button)
                            check(bool(proof_review.read(store,record.id,identifier)['verified_at']),'manual content confirmation saved: '+category)
                            check(next(t for t in store.get(record.id).tasks if t.id==tasks[title]).state=='pending','content confirmation leaves task pending: '+category)
                            box.reject()
                        with modal(ProofReviewDialog,review):click(dialog.review_button)
                        shot(dialog,'10-'+category+'-confirmed-not-complete')
                        click(dialog.complete_button)
                        check(next(t for t in store.get(record.id).tasks if t.id==tasks[title]).state=='done','explicit task completion: '+title)
                        check(proof_review.original(store,record.id,identifier).data==source.read_bytes(),'proof original bytes preserved: '+category)
                    w.detail.ensureWidgetVisible(w.detail.proof_buttons[tasks[title]]);settle()
                    with modal(ProofDialog,manager):click(w.detail.proof_buttons[tasks[title]])

                statement=document('synthetic-statement.png',['거래명세서','거래처: 통합시험상사','납품일: 2026-11-12','품목명: 종이컵 | 수량: 24 | 단위: 박스'])
                evidence('receipt','영수증 처리','statement',statement)
                check(proof_review.summaries(store)[record.id]['warning'],'pallet unknown still needs checking')
                slip=document('synthetic-pallet-slip.png',['파레트 전표','거래처: 통합시험상사','출고일: 2026-11-12','파레트 종류: AJ','규격: 1100x1100','수량: 1'])
                evidence('slip','전표 마감','pallet_slip',slip)
                current=store.get(record.id)
                check(all(t.state=='done' for t in current.tasks),'all five tasks done')
                check(not proof_review.summaries(store)[record.id]['warning'],'resolved proof warning removed')
                w.refresh();settle();row=next(r for r in w.rows if r['id']==record.id)
                check(row['work_complete'],'operational completion drives grey row')
                shot(host,'11-complete')
                # Same record remains accessible when switching actual tabs.
                composition.reveal_ocr();check(ocr.ocr_page.isVisible(),'revisit existing OCR page');composition.reveal_shipping()
                check(w.selected_id==record.id and tuple(ocr.original_words)==words,'shipment selection and OCR original survive tabs')
                check(asdict(store.get(untouched.id))==untouched_before,'unrelated synthetic record unchanged')
                check(store.request_evidence(record.id)['packet'].sources[0].data==request_bytes,'request original survives entire lifecycle')
                report['db_format']=store.connection.execute('PRAGMA user_version').fetchone()[0]
                check(report['db_format']==7,'DB format 7 preserved')
                keep['final']=asdict(current)
                if mode=='menu':
                    host.theme_choice.setCurrentIndex(1);settle()
                    def light_jl(box):shot(box,'13-light-jl');box.reject()
                    w.detail.ensureWidgetVisible(w.detail.jl_button);settle()
                    with modal(RequestDialog,light_jl):click(w.detail.jl_button)
                    def light_proof(box):
                        shot(box,'14-light-proof-manager')
                        def review(box):shot(box,'15-light-proof-review');box.reject()
                        with modal(ProofReviewDialog,review):click(box.review_button)
                        box.reject()
                    w.detail.ensureWidgetVisible(w.detail.proof_buttons[tasks['영수증 처리']]);settle()
                    with modal(ProofDialog,light_proof):click(w.detail.proof_buttons[tasks['영수증 처리']])
                    host.theme_choice.setCurrentIndex(0);settle()
                # Inspect compact final screen without changing source layout.
                area=host.screen().availableGeometry()
                host.resize(min(900,area.width()-40),max(host.minimumHeight(),min(650,area.height()-40)))
                host.move(area.topLeft());settle()
                check(area.contains(host.frameGeometry()),'compact window fits actual available screen')
                report['compact_window']=dict(logical_size=[host.width(),host.height()],available=[area.width(),area.height()],frame=[host.frameGeometry().width(),host.frameGeometry().height()])
                shot(host,'12-compact-complete')
            except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                for dialog in list(QApplication.topLevelWidgets()):
                    if dialog is composition.host:continue
                    if isinstance(dialog,QMessageBox):dialog.done(0)
                composition.request_exit()
        QTimer.singleShot(150,drive)

    report['screens_geometry']=[dict(size=[s.geometry().width(),s.geometry().height()],available=[s.availableGeometry().width(),s.availableGeometry().height()],ratio=s.devicePixelRatio()) for s in app.screens()]
    code=1
    try:
        code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
            enable_tray=False,guard_factory=Guard,show_errors=False,observer=observe,startup_manager=WindowsStartup(backend=MemoryRun()))
        if keep.get('final'):
            reopened=ShippingStore(root/'synthetic.sqlite3')
            try:
                check(asdict(reopened.get(keep['id']))==keep['final'],'same shipment and checklist survive repository reopen')
                from uni_data import jl_review
                check(jl_review.read(reopened,keep['id'])[0]['manual']['body']==keep['manual'],'manual request survives reopen')
                check(jl_storage.read(reopened,keep['id'])[0].body==keep['generated'],'generated request survives independently')
                for category in ('receipt','slip'):
                    check(bool(proof_review.read(reopened,keep['id'],keep[category])['verified_at']),'proof confirmation survives reopen: '+category)
            finally:reopened.close()
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=code==0 and not report['errors'] and bool(keep.get('final'))
    report['same_shipment_id']=keep.get('id')
    (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(passed=report['passed'],checks=len(report['checks']),errors=report['errors'],output=str(root)),ensure_ascii=False),flush=True)
    return 0 if report['passed'] else 1
