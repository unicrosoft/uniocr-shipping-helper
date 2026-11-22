"""Opt-in native/frozen queue QA. All DB connections are confined to a fresh test folder."""
from contextlib import contextmanager
from datetime import datetime
from io import BytesIO
from pathlib import Path
import hashlib,json,os,sys,time
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QTimer,Qt,QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox


def run(app,output,mode):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from shipping_store import ShippingStore,Shipment,Item,Task
    from proof_files import ProofFile
    import proof_storage as storage
    from uni_data import proof_review,delivery_storage
    from proof_queue_data import capture,distinct_reasons,short_reasons
    from proof_queue_ui import ProofQueueDialog
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    report={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'mode':mode,'checks':[],
            'business_database_used':False,'synthetic_only':True,'qt_scale':os.environ.get('QT_SCALE_FACTOR','1')}
    failures=[];keep={};dialogs=[]
    def check(value,text):
        report['checks'].append({'name':text,'passed':bool(value)})
        if not value:raise AssertionError(text)
    def audit(event,args):
        if event!='sqlite3.connect' or str(args[0])==':memory:':return
        value=str(args[0])
        if value.startswith('file:'):
            from urllib.parse import unquote,urlsplit
            value=unquote(urlsplit(value).path).lstrip('/')
        if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside test folder')
    sys.addaudithook(audit)
    class Guard:
        accepting=True
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):self.accepting=False
        def close(self):pass
    @contextmanager
    def answer(value):
        timer=QTimer();timer.setInterval(10)
        def click():
            box=QApplication.activeModalWidget()
            if isinstance(box,QMessageBox) and box.button(value) is not None:QTest.mouseClick(box.button(value),Qt.MouseButton.LeftButton)
        timer.timeout.connect(click);timer.start()
        try:yield
        finally:timer.stop()
    def wait(predicate,text,timeout=60):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise AssertionError('Timeout: '+text)
    def source():
        image=Image.new('RGB',(900,1200),'white');draw=ImageDraw.Draw(image)
        font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',32)
        for i,text in enumerate(('거래명세서','거래처: 검수 합성 A','품목명: 합성 컵','수량: 12 박스')):draw.text((50,60+i*100),text,font=font,fill='black')
        out=BytesIO();image.save(out,format='PNG');data=out.getvalue()
        return ProofFile('합성 거래명세서.png','image/png',data,hashlib.sha256(data).hexdigest())
    def observe(composition,guard):
        def drive():
            d=None
            try:
                store=composition.store;w=composition.shipping.workspace;composition.reveal_shipping()
                w.clock=lambda:datetime(2034,6,21,10)
                records=[]
                with store._transaction():
                    for i in range(105):
                        records.append(store.save(Shipment(customer='검수 합성 '+(chr(65+i) if i<5 else str(i)),shipping_company='jiwoo',
                            request_date='2034-06-21',unloading_date='2034-06-22',arrival_request='11:00',items=[Item('합성 컵','12','박스')])))
                original=source();record=records[0];proof_id=storage.add(store,record,'statement',[original])[0]
                storage.set_pallet(store,record,'no',0)
                third=records[2];third_id=storage.add(store,third,'pallet_slip',[original])[0];delivery_storage.set_completed(store,third,True,0)
                last=records[4];last.tasks.append(Task('영수증 처리'));records[4]=store.save(last)
                # Keep a processed row in the same session, using existing completion decisions.
                fourth=records[3];fourth_id=storage.add(store,fourth,'statement',[original])[0];storage.set_pallet(store,fourth,'no',0)
                data=proof_review.read(store,fourth.id,fourth_id)
                proof_review.confirm(store,fourth,fourth_id,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])
                delivery_storage.set_completed(store,fourth,True,0)
                for task in fourth.tasks:task.state='done'
                records[3]=store.save(fourth)
                w.show_inquiry('all');w.search.setText('검수 합성');w.refresh()
                identities=capture(store,w.review_scope)
                check(len(identities)==105 and w.inquiry.count==105 and len(w.rows)==100,'current inquiry captures all 105 shipments beyond visible page')
                baseline=store.get(record.id);original_hash=hashlib.sha256(original.data).hexdigest()
                d=ProofQueueDialog(store,identities,w.review_scope.caption,w,selected_id=record.id);dialogs.append(d);w.proof_dialog=d;d.show()
                wait(lambda:d.isVisible(),'queue visible')
                check(d.list.count()==105 and d.panel is not None,'native queue has 105 rows and one source panel')
                check(d.ocr.shipment_id==record.id,'OCR owner bound to selected shipment')
                # Run the unchanged existing isolated OCR engine on generated proof pixels.
                QTest.mouseClick(d.retry_button,Qt.MouseButton.LeftButton)
                wait(lambda:not d.ocr.running,'existing proof OCR finishes',90)
                data=proof_review.read(store,record.id,proof_id)
                check(data['state']=='ready' and data['raw'] and data['raw']['offline'],'existing local proof OCR completes and is stored offline')
                check(any(page['words'] for page in data['raw']['pages']),'actual OCR returns recognized words from synthetic image')
                raw_before=json.dumps(data['raw'],ensure_ascii=False,sort_keys=True)
                check(not data['verified_at'] and next(t for t in store.get(record.id).tasks if t.title=='영수증 처리').state=='pending','OCR does not approve proof or complete task')
                d.panel.note.setPlainText('native synthetic verification note')
                with answer(QMessageBox.StandardButton.Yes):QTest.mouseClick(d.confirm_button,Qt.MouseButton.LeftButton)
                check(bool(proof_review.read(store,record.id,proof_id)['verified_at']) and d.position==identities.index(record.id),'confirmation saves one file and does not move')
                check(next(t for t in store.get(record.id).tasks if t.title=='영수증 처리').state=='pending','confirmation does not complete checklist')
                # Change only a synthetic fixture, then use the approved read-only recheck route.
                d.panel.note.setPlainText('unsaved recheck memo')
                edited=store.get(record.id);edited.unloading_place='경기 가상시 합성로 144';store.save(edited)
                d.ocr_changed();app.processEvents()
                current=proof_review.read(store,record.id,proof_id)
                check(d.recheck_notice.isVisible() and not d.confirm_button.isEnabled(),'changed review shows contextual recheck entry and existing conflict guard')
                check(d.recheck_button.text()=='최신 자료로 재검수' and 'OCR' in d.recheck_hint.text(),'entry names current-data recheck separately from OCR')
                d.grab().save(str(root/'recheck-changed.png'))
                panel=d.panel
                with answer(QMessageBox.StandardButton.Cancel):QTest.mouseClick(d.recheck_button,Qt.MouseButton.LeftButton)
                check(d.panel is panel and d.panel.note.toPlainText()=='unsaved recheck memo','cancel recheck retains original panel and unsaved memo')
                writes=store.connection.total_changes
                with answer(QMessageBox.StandardButton.Discard):QTest.mouseClick(d.recheck_button,Qt.MouseButton.LeftButton)
                check(d.record.id==record.id and d.panel.identifier==proof_id and d.position==identities.index(record.id),'recheck retains shipment file and queue position')
                check(store.connection.total_changes==writes,'recheck makes no database writes')
                after=proof_review.read(store,record.id,proof_id)
                check(after==current and len(after['runs'])==len(current['runs']),'recheck neither enqueues OCR nor changes review history')
                check(not after['verified_at'] and next(t for t in store.get(record.id).tasks if t.title=='영수증 처리').state=='pending','recheck never confirms or completes work')
                check('대조 중' in d.recheck_text.text() and d.confirm_button.isEnabled(),'current data can be checked under unchanged manual confirmation rules')
                for width,height in ((1100,740),(700,460)):
                    area=d.screen().availableGeometry();d.resize(min(width,area.width()-20),min(height,area.height()-35));app.processEvents()
                    check(d.recheck_button.isVisible() and d.rect().contains(d.recheck_button.mapTo(d,d.recheck_button.rect().bottomRight())),
                          'recheck entry remains accessible '+str(width))
                    check(all(b.isVisible() and d.footer.isAncestorOf(b) and d.rect().contains(b.mapTo(d,b.rect().bottomRight()))
                              for b in (d.confirm_button,d.complete_button,d.previous,d.next)),'fixed actions remain accessible with recheck notice '+str(width))
                    d.grab().save(str(root/f'recheck-current-{width}.png'))
                d.panel.note.setPlainText('native synthetic recheck verification note')
                with answer(QMessageBox.StandardButton.Yes):QTest.mouseClick(d.confirm_button,Qt.MouseButton.LeftButton)
                check(not d.recheck_notice.isVisible() and d.position==identities.index(record.id),'only explicit confirmation resolves recheck without navigation')
                d.panel.note.setPlainText('unsaved memo remains after task completion')
                QTest.mouseClick(d.complete_button,Qt.MouseButton.LeftButton)
                check(next(t for t in store.get(record.id).tasks if t.title=='영수증 처리').state=='done','named task completion saves existing task')
                check(d.panel.note.toPlainText().startswith('unsaved') and '미저장' in d.save_hint.text(),'task completion retains unsaved memo in footer')
                with answer(QMessageBox.StandardButton.Cancel):QTest.mouseClick(d.next,Qt.MouseButton.LeftButton)
                check(d.record.id==record.id and d.panel.note.toPlainText(),'cancel next preserves original selection and memo')
                with answer(QMessageBox.StandardButton.Cancel):d.reject()
                check(d.isVisible() and d.panel.note.toPlainText(),'cancel closing preserves memo and window')
                with answer(QMessageBox.StandardButton.Discard):d.go(identities.index(records[1].id))
                check(d.panel is None and not d.confirm_button.isEnabled() and not d.complete_button.isEnabled(),'missing-proof screen disables confirmation and receipt completion')
                d.grab().save(str(root/'missing-proof.png'))
                d.go(identities.index(third.id));why=distinct_reasons(d.rows[d.position])
                check(len(why)==3 and short_reasons(d.rows[d.position])[-1]=='외 1건의 증빙 사유','three legacy reasons shortened to two plus extra count')
                check(all(value in d.reasons.text() and value in d.list.item(d.position).toolTip() for value in why),'all reasons accessible in detail and tooltip')
                check(not d.complete_button.isEnabled(),'unknown pallet blocks slip completion using existing rule')
                d.grab().save(str(root/'three-reasons.png'))
                d.go(identities.index(records[4].id));d.category.setCurrentIndex(d.category.findData('receipt'))
                check(d.current_task is None and not d.complete_button.isEnabled(),'multiple linked tasks never chosen automatically')
                d.go(identities.index(record.id))
                if d.panel is not None and d.panel.view.words:
                    d.panel.view.select([0]);expected_copy=d.panel.view.selected_text();d.panel.copy_selection()
                    wait(lambda:app.clipboard().text()==expected_copy,'original selected text copied',3)
                    check(bool(expected_copy) and app.clipboard().text()==expected_copy,'original selected text still copies unchanged')
                for width,height in ((1100,740),(700,460)):
                    area=d.screen().availableGeometry();d.resize(min(width,area.width()-20),min(height,area.height()-35));app.processEvents()
                    check(d.width()<=area.width() and d.height()<=area.height(),'queue fits available screen '+str(width))
                    for b in (d.confirm_button,d.complete_button,d.previous,d.next):
                        check(d.footer.isAncestorOf(b) and b.isVisible() and d.rect().contains(b.mapTo(d,b.rect().topLeft())) and d.rect().contains(b.mapTo(d,b.rect().bottomRight())),
                              'footer button visible '+b.accessibleName()+' at '+str(width))
                    geometry=d.footer.geometry();d.panel_area.verticalScrollBar().setValue(d.panel_area.verticalScrollBar().maximum());app.processEvents()
                    check(d.footer.geometry()==geometry,'body scrolling leaves footer fixed at '+str(width))
                    d.grab().save(str(root/f'queue-{width}.png'))
                check(d.list.count()==105 and d.rows[identities.index(records[3].id)]['work_complete'],'processed rows retained and existing whole-work completion reused')
                check(hashlib.sha256(storage.load(store,record.id,proof_id).data).hexdigest()==original_hash,'attachment original bytes preserved')
                check(json.dumps(proof_review.read(store,record.id,proof_id)['raw'],ensure_ascii=False,sort_keys=True)==raw_before,'confirm and completion preserve OCR original')
                check(store.get(record.id).items==baseline.items and store.get(record.id).unloading_date==baseline.unloading_date,'items and original schedule preserved')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'database stays schema 10')
                keep.update(shipment=record.id,proof=proof_id,hash=original_hash,raw=raw_before)
            except Exception as exc:failures.append(type(exc).__name__+': '+str(exc))
            finally:
                app.clipboard().clear()
                for dialog in dialogs:
                    if dialog.panel is not None:dialog.panel.note.clear()
                    dialog.reject();dialog.deleteLater()
                composition.shipping.workspace.proof_dialog=None
                app.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents();composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
                namespace='ProofQueueQA-'+uuid4().hex[:10],enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if keep:
        store=ShippingStore(root/'test.sqlite3')
        try:
            data=proof_review.read(store,keep['shipment'],keep['proof'])
            check(data['verified_at'] and any(e['note']=='native synthetic verification note' for e in data['events']),'confirmation and note survive database reopen')
            check(hashlib.sha256(storage.load(store,keep['shipment'],keep['proof']).data).hexdigest()==keep['hash'],'original remains accessible after reopen')
        finally:store.close()
    report.update(passed=code==0 and not failures,errors=failures)
    (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
