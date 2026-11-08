"""Opt-in native regression: real OCR footer fields through confirmed dispatch and reopen."""
import json,sys,subprocess,types
from pathlib import Path
from dataclasses import asdict

from PySide6.QtWidgets import QApplication,QDialogButtonBox,QMessageBox
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from request_verification import window_for,wait,close
from editor_verification import settle
from shipping_app import ShippingWindow
from request_document import SourceInput
from jl_ui import CompanySelection
import jl_storage as storage



def run(destination,*,reopening=False):
    root=Path(destination).resolve()
    reopen=reopening
    if not reopen:
        root.mkdir(parents=True,exist_ok=False)
        (root/'footer-qa.json').write_text(json.dumps({'synthetic_only':True}),encoding='utf-8')
    else:
        if json.loads((root/'footer-qa.json').read_text(encoding='utf-8')).get('synthetic_only') is not True:return 1
    app=QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'real_ocr':not reopen,'checks':[],'issues':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    def choose_import(path,cancel=False):
        errors=[];handled=[];timer=QTimer();timer.setInterval(20)
        def tick():
            dialog=app.activeModalWidget()
            if not isinstance(dialog,CompanySelection):return
            timer.stop();handled.append(True)
            try:
                check(all(not c.currentData() for c in dialog.choices),'OCR company selection starts unassigned')
                check(len(window.store.list())==1,'no new shipment saved before company approval')
                if cancel:dialog.reject();return
                ok=dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
                QTest.mouseClick(ok,Qt.MouseButton.LeftButton)
                check(dialog.selected is None and dialog.isVisible(),'blank company blocks approval without partial save')
                for choice in dialog.choices:choice.setCurrentIndex(choice.findData('hyundai'))
                QTest.mouseClick(ok,Qt.MouseButton.LeftButton)
            except Exception as exc:errors.append(exc);dialog.done(0)
        timer.timeout.connect(tick);timer.start()
        watchdog=QTimer();watchdog.setSingleShot(True)
        def timeout():
            errors.append(AssertionError('OCR/company dialog timed out'))
            dialog=app.activeModalWidget()
            if dialog is not None:dialog.reject()
        watchdog.timeout.connect(timeout);watchdog.start(120000)
        try:window.import_requests((SourceInput(path=str(path)),))
        finally:timer.stop();watchdog.stop()
        if errors:raise errors[0]
        check(bool(handled),'real OCR reaches production company selection dialog')
    def dispatch(button,fill):
        errors=[];handled=[];timer=QTimer();timer.setInterval(15)
        def tick():
            dialog=window.workspace.jl_dialog
            if dialog is None or not dialog.isVisible():return
            timer.stop();handled.append(True)
            try:fill(dialog)
            except Exception as exc:errors.append(exc)
            finally:dialog.done(0)
        watchdog=QTimer();watchdog.setSingleShot(True)
        def expired():
            errors.append(AssertionError('dispatch form timed out'))
            if window.workspace.jl_dialog is not None:window.workspace.jl_dialog.done(0)
        watchdog.timeout.connect(expired);watchdog.start(30000)
        timer.timeout.connect(tick);timer.start()
        window.workspace.detail.ensureWidgetVisible(button);settle(app)
        try:QTest.mouseClick(button,Qt.MouseButton.LeftButton)
        finally:timer.stop();watchdog.stop()
        if errors:raise errors[0]
        check(bool(handled),'detail action opens expected production dialog')
    try:
        window=window_for(root);window.choose_companies=types.MethodType(ShippingWindow.choose_companies,window)
        window.show();settle(app);store=window.store;w=window.workspace
        if reopen:
            config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
            r=store.get(config['id']);archive=store.request_evidence(r.id)
            check(r.shipping_company=='hyundai' and r.dispatch_method=='jl','selected company and method persist')
            check(storage.dispatch_task(r).state=='done' and storage.dispatch_task(r).completed_at==config['completed_at'],'acceptance and exact completion time persist')
            draft,_=storage.read(store,r.id);confirmed,_=storage.read(store,r.id,confirmation=True)
            check(draft.reference_fare=='70000' and confirmed.confirmed_fare=='82000','reference and edited confirmed fares persist independently')
            check(confirmed.phone=='010-3333-4444' and confirmed.driver=='합성 배정기사','edited assignment persists')
            check(archive['packet'].sources[0].data==Path(config['source']).read_bytes(),'stored original survives process restart byte-for-byte')
            check(asdict(store.get(config['old_id']))==config['old_state'],'pre-existing synthetic record unchanged after restart')
            check(len(storage.history(store,r.id))==config['events'],'all draft/copy/assignment histories persist')
            w.focus_registered(r);settle(app)
            check('배차 완료' in w.detail.jl_state.text() and r.status=='active','assignment visible without marking shipment delivery complete')
        else:
            from PIL import Image,ImageDraw,ImageFont
            from classification_verification import make_column_form
            from shipping_store import Shipment
            from dispatch_rules import defaults
            from product_version import VERSION
            check(VERSION=='3.32','native workflow runs version 3.32')
            old=store.save(Shipment(customer='보존 대상 합성 출고',shipping_company='jiwoo',memo='기존 합성 메모'))
            old_state=asdict(old)
            path=make_column_form(root)
            with Image.open(path) as original:
                img=Image.new('RGB',(1800,1640),'white');img.paste(original,(0,0))
            draw=ImageDraw.Draw(img);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
            draw.text((70,1220),'상차일: 2030-06-03',font=font,fill='black')
            draw.text((70,1340),'상차시간: 11:00',font=font,fill='black')
            draw.text((70,1460),'상차지: '+defaults().daeso,font=font,fill='black');img.save(path)
            original_bytes=path.read_bytes()
            choose_import(path,cancel=True)
            check(len(store.list())==1 and asdict(store.get(old.id))==old_state,'company cancel leaves existing data and registers no new shipment')
            choose_import(path)
            check(len(store.list())==2,'same real OCR document registers exactly one shipment after explicit approval')
            record=w.current;archive=store.request_evidence(record.id);archive_before=archive
            report['ocr_fields']={k:getattr(record,k) for k in ('customer','recipient','loading_date','loading_time','loading_place','unloading_date','arrival_request','unloading_place','transport','special')}
            report['ocr_items']=[asdict(i) for i in record.items]
            check(record.shipping_company=='hyundai' and store.intake(record.id)['state']=='unreviewed','approved company saves while OCR remains unreviewed')
            check(record.customer=='가상테스트회사' and record.loading_date=='2030-06-03','real OCR classifies customer and loading date')
            check(record.loading_time=='11:00' and record.loading_place==defaults().daeso,'footer loading time and exact address automatically fill without manual correction')
            check(record.unloading_date=='2030-06-04' and record.arrival_request=='11시 도착','real OCR reuses explicit document year and arrival condition')
            check(record.unloading_place=='합성시 가상로 99','real OCR links unloading address')
            check([(i.name,i.quantity,i.unit) for i in record.items]==[('합성컵','3','박스'),('합성뚜껑','5','박스')],'real OCR connects both item quantities without splitting one delivery')
            check(archive['packet'].sources[0].data==path.read_bytes() and bool(archive['packet'].sources[0].pages[0].words),'archive retains source bytes and actual recognized words')
            check(archive['classification']['proposed']['shipping_company']=='','archive original proposal does not infer human-selected company')
            report['calendar_date_after_registration']=w.day.date().toString('yyyy-MM-dd')
            check(w.selected_id==record.id and any(row['id']==record.id for row in store.list(on_date=report['calendar_date_after_registration'])),'registration returns to intake-related calendar and selected detail')
            original_record=asdict(record);completed=[]
            def compose(dialog):
                check(dialog.company.currentData()=='hyundai' and dialog.inputs['boxes'].text()=='8','JL form reuses same OCR shipment company and sums only clear boxes')
                check(dialog.inputs['loading_date'].text()==record.loading_date and dialog.inputs['loading_place'].text()==record.loading_place,'JL form reuses actual OCR loading date/address')
                check(not dialog.inputs['reference_fare'].text() and not dialog.inputs['pallet_quantity'].text(),'no example fare or invented pallet data')
                dialog.method.setCurrentIndex(dialog.method.findData('jl'))
                # Exercise real validation alert, closing only that alert with a timer.
                alerts=[];timer=QTimer();timer.setInterval(10)
                def answer():
                    box=app.activeModalWidget()
                    if isinstance(box,QMessageBox):alerts.append(box.text());box.accept()
                timer.timeout.connect(answer);timer.start();previous=app.clipboard().text()
                try:QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton)
                finally:timer.stop()
                check(alerts and all(s in alerts[0] for s in ('차량','하차지 연락처','기존 운임비')),'one validation alert lists all missing dispatch inputs')
                check(app.clipboard().text()==previous and storage.dispatch_task(store.get(record.id)).state=='pending','validation failure cannot copy or complete acceptance')
                for key,value in {'vehicle':'1톤 윙','destination_phone':'010-1234-5678','reference_fare':'70000','payment':'착불'}.items():dialog.inputs[key].setText(value)
                dialog.generate();dialog.body.appendPlainText('합성 사용자 전달 문구');body=dialog.body.toPlainText()
                dialog.save()
                check(dialog.saved is not None and storage.dispatch_task(store.get(record.id)).state=='pending','draft save retains input without completing dispatch')
                QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton);wait(app,lambda:not dialog.pending)
                check(app.clipboard().text()==body and '복사되었습니다' in dialog.error.text(),'real protected clipboard contains exact edited request body')
                task=storage.dispatch_task(store.get(record.id));check(task.state=='done' and bool(task.completed_at),'successful copy completes same shipment acceptance and timestamp')
                completed.append(task.completed_at);events=storage.history(store,record.id);history=store.history(record.id)
                QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton);wait(app,lambda:not dialog.pending)
                check(events==storage.history(store,record.id) and history==store.history(record.id),'repeat copy creates no duplicated completion or copy history')
                check('접수 완료' in w.detail.jl_state.text() and '미확정' in w.detail.jl_state.text(),'calendar detail distinguishes receipt from driver assignment')
                dialog.grab().save(str(root/'request.png'))
            dispatch(w.detail.jl_button,compose)
            def assign(dialog):
                check(not dialog.inputs['confirmed_fare'].text(),'reference fare is not auto-filled as confirmed fare')
                QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
                check(dialog.saved is None and '기사' in dialog.error.text(),'missing assignment fields cannot mark dispatch complete')
                for key,value in {'driver':'합성 배정기사','vehicle':'가상 1234','phone':'010-2222-3333','confirmed_fare':'80000','note':'합성 배차 메모'}.items():dialog.inputs[key].setText(value)
                QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
                check(dialog.saved is not None,'complete driver/vehicle/phone/fare saves for the same shipment')
            dispatch(w.detail.confirmation_button,assign)
            def edit(dialog):
                dialog.inputs['confirmed_fare'].setText('82000');dialog.inputs['phone'].setText('010-3333-4444')
                QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
            dispatch(w.detail.confirmation_button,edit)
            current=store.get(record.id);saved_draft,_=storage.read(store,record.id);confirmed,_=storage.read(store,record.id,confirmation=True)
            check(saved_draft.reference_fare=='70000' and confirmed.confirmed_fare=='82000','reference fare stays separate after assignment edit')
            check(len([e for e in storage.history(store,record.id) if '배차 완료' in e['action']])==2,'initial and edited assignment histories both remain')
            compare=asdict(current)
            for name in ('version','updated_at','dispatch_method','tasks'):compare[name]=original_record[name]
            check(compare==original_record,'dispatch draft/confirmation preserve original dates addresses items notes driver and shipping status')
            check(store.request_evidence(record.id)==archive_before and path.read_bytes()==original_bytes,'OCR archive and original file stay unchanged end-to-end')
            check(asdict(store.get(old.id))==old_state,'unrelated existing synthetic record unchanged end-to-end')
            check(any(r['id']==record.id for r in store.list(query='합성 배정기사')),'confirmed driver is available to integrated search')
            w.focus_registered(current);settle(app);w.grab().save(str(root/'calendar.png'))
            config={'id':record.id,'completed_at':completed[0],'source':str(path),'old_id':old.id,'old_state':old_state,'events':len(storage.history(store,record.id))}
            (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
            close(app,window);window=None
            command=([sys.executable,'--verify-footer-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-footer-reopen',str(root)])
            result=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
            reopened=json.loads((root/'reopen.json').read_text(encoding='utf-8'));report['reopen']=reopened
            check(result.returncode==0 and reopened['passed'],'fresh process resumes same OCR-to-confirmed-dispatch shipment')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio()
        report['flow_completed']=True
        report['passed']=not report['issues']
    except Exception as exc:
        report['issues'].append({'stage':'workflow','error':type(exc).__name__,'detail':str(exc)})
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear()
        (root/('reopen.json' if reopen else 'workflow.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    return run(destination,reopening=True)
