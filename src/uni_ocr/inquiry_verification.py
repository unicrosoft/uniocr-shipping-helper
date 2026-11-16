"""Opt-in synthetic inquiry workflow. Never opens the default business database."""
from pathlib import Path
from dataclasses import asdict
import json,sys
from PySide6.QtCore import Qt,QTimer,QDate
from PySide6.QtWidgets import QApplication,QMessageBox,QDialog
from request_verification import window_for,close,wait
from shipping_store import Shipment,Item,ShippingStore
from shipping_query import VIEWS
from jl_dispatch import Confirmation
import jl_storage,delivery_storage,proof_storage


def exercise(app,window,root,check):
    s=window.store;w=window.workspace
    def make(**kw):
        args=dict(customer='합성 거래처',shipping_company='jiwoo',loading_date='2026-11-09',loading_time='11:00',
            unloading_date='2026-11-10',arrival_request='오전 중',dispatch_method='gosok',items=[Item('합성 품목','2','박스')])
        args.update(kw);return s.save(Shipment(**args))
    waiting=make();received=make(customer='수신 합성');confirmed=make(customer='배정 합성');visit=make(customer='방문 합성',shipment_type='visit',visit_date='2026-11-09',visit_start='10:00')
    cancelled=make(customer='취소 합성',status='cancelled',cancel_reason='합성 검사');completed=make(customer='완료 합성',status='completed')
    for record in (received,confirmed):
        next(t for t in record.tasks if t.title=='배차 접수').state='done'
        result=s.save(record)
        if record.id==received.id:received=result
        else:confirmed=result
    jl_storage.save_confirmation(s,confirmed,Confirmation(driver='합성 기사',vehicle='12가3456',phone='010-1234-5678',confirmed_fare='10000',confirmed_at='2026-11-08T11:00:00'),0)
    delivery_storage.set_completed(s,confirmed,True,0);delivery_storage.set_completed(s,visit,True,0)
    expected={'all':{r.id for r in (waiting,received,confirmed,visit,cancelled,completed)},
              'waiting':{r.id for r in (waiting,cancelled,completed)},'received':{received.id},'confirmed':{confirmed.id},'delivered':{confirmed.id,visit.id}}
    before={r.id:asdict(s.get(r.id)) for r in (waiting,received,confirmed,visit,cancelled,completed)}
    window.show();window.resize(1200,850);app.processEvents()
    check(w.mode=='day','startup remains daily')
    for key,values in expected.items():
        w.inquiry_buttons[key].click();app.processEvents()
        check({r['id'] for r in w.rows}==values,key+' uses exact independent states')
        check(w.inquiry.count==len(values),key+' counts shipments once')
        check(w.detail_panel.isVisible() and w.search_splitter.orientation()==Qt.Orientation.Horizontal,key+' shares right-side details')
    w.show_inquiry('all');w.search.setText('010-1234-5678');w.refresh_search()
    check([r['id'] for r in w.rows]==[confirmed.id],'confirmation phone search')
    w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai'));app.processEvents()
    check(w.inquiry.count==0,'combined filters show explicit empty result')
    w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('all'));w.search.clear();w.refresh_search()
    check(w.inquiry.count==6,'clearing query restores results')
    w.inquiry.basis.setCurrentIndex(w.inquiry.basis.findData('loading'));w.inquiry.period.setCurrentIndex(w.inquiry.period.findData('custom'))
    w.inquiry.start.setDate(QDate(2026,11,9));w.inquiry.end.setDate(QDate(2026,11,9));w.refresh_search()
    check(w.inquiry.count==6,'explicit date basis range')
    w.search.setText('수신 합성');w.refresh_search();selected=w.selected_id
    errors=[];timer=QTimer(window);timer.setInterval(10)
    def edit():
        if w.editor is None:return
        timer.stop()
        try:w.editor.inputs['recipient'].setText('검수 후 수정');w.editor.save()
        except Exception as exc:errors.append(exc);w.editor.done(0)
    timer.timeout.connect(edit);timer.start()
    try:w.edit_record()
    finally:timer.stop()
    if errors:raise errors[0]
    check(w.search.text()=='수신 합성' and w.selected_id==selected and s.get(selected).recipient=='검수 후 수정','existing editor saves and preserves inquiry conditions and selection')
    for size in ((1200,850),(800,650),(640,480)):
        from editor_verification import settle
        from PySide6.QtCore import QPoint,QRect
        window.resize(*size);settle(app)
        detail_height=w.detail.viewport().height()
        w.inquiry.conditions_button.click();settle(app)
        check(w.inquiry.basis.width()>0 and w.search_list.width()>0,'resized inquiry controls and list remain usable '+str(size))
        window.grab().save(str(root/f'inquiry-{size[0]}.png'))
        check(w.inquiry.filters.rect().contains(QRect(w.inquiry.sort.mapTo(w.inquiry.filters,QPoint()),w.inquiry.sort.size())),
              'sort control fits separate condition grid '+str(size))
        check(w.inquiry.filters.geometry().bottom()<w.inquiry.range_box.geometry().top(),'wrapped filters never overlap date inputs '+str(size))
        for control in (w.inquiry.start,w.inquiry.end):
            check(control.lineEdit().contentsRect().width()>=control.fontMetrics().horizontalAdvance('2026.11.09'),
                  'date text fits completely '+str(size))
        check(w.detail.viewport().height()==detail_height,'condition dialog never shrinks existing detail '+str(size))
        check(w.inquiry.dialog.rect().contains(QRect(w.inquiry.close_button.mapTo(w.inquiry.dialog,QPoint()),w.inquiry.close_button.size())),
              'condition close remains reachable '+str(size))
        w.inquiry.dialog.reject();settle(app)
    w.show_daily();app.processEvents();check(w.mode=='day','return to daily')
    w.show_search();app.processEvents();check(w.search.text()=='수신 합성','return retains search input')
    # Actual UI confirmation is driven through a native message box, not a direct storage call.
    w.inquiry.period.setCurrentIndex(w.inquiry.period.findData('all'));w.search.setText('수신 합성');w.refresh_search()
    timer=QTimer(window);timer.setInterval(10)
    def accept():
        modal=QApplication.activeModalWidget()
        if isinstance(modal,QMessageBox):timer.stop();modal.button(QMessageBox.StandardButton.Yes).click()
    timer.timeout.connect(accept);timer.start()
    try:w.detail.delivery_button.click()
    finally:timer.stop()
    check(bool(delivery_storage.read(s,received.id)['completed_at']),'native delivery confirmation stores independent completion')
    check(s.get(received.id).status=='active','delivery confirmation does not finish checklist or progress')
    w.show_inquiry('delivered');check(received.id in {r['id'] for r in w.rows},'delivery view refreshes after UI save')
    # Attach an actual synthetic image; existing proof policy and bytes stay authoritative.
    from proof_files import load as load_proof
    from PIL import Image
    path=root/'synthetic-proof.png';Image.new('RGB',(40,30),'white').save(path)
    f=load_proof(path);proof_id=proof_storage.add(s,s.get(received.id),'statement',[f])[0]
    w.selected_id=received.id;w.refresh()
    check(w.current.id==received.id and proof_storage.context(s,w.current)['receipt']==1,'existing details reflect attached proof')
    check(proof_storage.load(s,received.id,proof_id).data==f.data,'opening proof keeps original bytes')
    # Everything else in the existing shipment payload is preserved except the explicit edit.
    before[received.id]['recipient']='검수 후 수정';before[received.id]['version']=s.get(received.id).version
    before[received.id]['updated_at']=s.get(received.id).updated_at
    check(all(asdict(s.get(i))==value for i,value in before.items()),'inquiry never duplicates or silently changes source shipments')
    return received.id


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'checks':[],'production_db_opened':False,'offline':True}
    previous_hook=sys.excepthook;callback_errors=[]
    def callback_error(kind,value,trace):callback_errors.append(kind.__name__)
    sys.excepthook=callback_error
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);identifier=exercise(app,window,root,check)
        report['screen_ratio']=window.devicePixelRatioF();close(app,window);window=None
        # Reopen the same isolated DB through the full app and check initial navigation too.
        window=window_for(root)
        check(window.workspace.mode=='day','restart starts on daily')
        check(bool(delivery_storage.read(window.store,identifier)['completed_at']),'delivery confirmation survives restart')
        check(proof_storage.context(window.store,window.store.get(identifier))['receipt']==1,'proof attachment survives restart')
        close(app,window);window=None
        invalid=root/'invalid-storage';invalid.mkdir()
        broken=invalid/'shipping.sqlite3';broken.write_bytes(b'preserve invalid synthetic database')
        window=window_for(invalid);window.show();app.processEvents()
        check(window.workspace is None,'invalid storage keeps recovery screen')
        window.ocr_button.click();check(window.pages.currentWidget() is window.ocr_page,'OCR remains accessible without shipping storage')
        window.shipping_button.click();check(window.pages.currentWidget() is window.shipping_page,'return from OCR to storage recovery')
        check(broken.read_bytes()==b'preserve invalid synthetic database','invalid original is never initialized or changed')
        check(not callback_errors,'no unhandled UI callback errors')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        sys.excepthook=previous_hook
        report['callback_errors']=callback_errors
        if callback_errors:report['passed']=False
        (root/'inquiry-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
