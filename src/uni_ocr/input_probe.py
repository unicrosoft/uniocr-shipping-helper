"""Opt-in synthetic native QA for input/review UI; never uses a business DB."""
from dataclasses import asdict
from datetime import datetime
import hashlib,json,sys
import time
from windows_startup import WindowsStartup
from pathlib import Path
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QDate,QTime,QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QMessageBox


def wait_startup_backup(app,composition,*,timeout=15):
    """QA readiness only: let the real backup complete; never disable/cancel it."""
    backup=composition.shipping.backups
    end=time.monotonic()+timeout
    while True:
        app.processEvents()
        if not backup.start_timer.isActive() and not backup.busy:
            if getattr(backup,'last_failed',False) or not any(p.get('valid') for p in backup.points):
                raise AssertionError('Startup backup failed; keyboard test was not started')
            if QApplication.activeModalWidget() is not None:
                raise AssertionError('A competing modal remains after startup backup')
            return
        if time.monotonic()>=end:raise AssertionError('Startup backup is not ready; keyboard test was not started')
        time.sleep(.01)  # Release the GIL for the real Python backup worker.


def send_ready_key(app,control,code,modifier,check,observations):
    app.processEvents();dialog=control.window()
    ready=(app.activeWindow() is dialog and app.focusWidget() is control
           and app.activeModalWidget() in (None,dialog) and control.isVisible() and control.isEnabled())
    observations.append(dict(key=int(code),ready=ready,active_editor=app.activeWindow() is dialog,
        global_focus_matches=app.focusWidget() is control,competing_modal=app.activeModalWidget() not in (None,dialog)))
    check(ready,'keyboard target active and unobstructed before '+str(code))
    QTest.keyClick(control,code,modifier)
    app.processEvents()


def synthetic_packet():
    from core import Word
    from request_document import png_bytes,PageEvidence,SourceEvidence,RequestPacket
    lines=['요청일: 2034-06-21','거래처: 합성 요청 거래처','수신인: 합성수신',
        '상차지: 충북 음성군 합성로 1','하차지: 서울 합성로 2','상차일: 2034-06-21',
        '하차일: 2034-06-22','도착요청시간: 오전 중',
        '품목: SyntheticA 수량: 12 단위: 박스','품목: SyntheticB 수량: 7 단위: 박스','특이사항: 합성 원문 보존']
    image=Image.new('RGB',(1200,1600),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',28);words=[]
    for line,text in enumerate(lines):
        x=30;y=30+line*65
        for order,token in enumerate(text.split()):
            width=int(draw.textlength(token,font=font));draw.text((x,y),token,font=font,fill='black')
            words.append(Word(token,((x,y),(x+width,y),(x+width,y+38),(x,y+38)),line,order,.3 if token=='합성수신' else .98))
            x+=width+12
    data=png_bytes(image);page=PageEvidence(0,1200,1600,0,data,tuple(words),tuple(words))
    source=SourceEvidence(uuid4().hex,'합성 요청서.png','image/png',data,hashlib.sha256(data).hexdigest(),(page,))
    return RequestPacket((source,),{'engine':'synthetic recognized-text fixture','offline':True,'year_reference_date':'2034-06-21'})


def run(app,output,mode):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from shipping_store import Shipment,Item,ShippingStore
    from shipping_ui import ShipmentEditor
    from request_review import RequestReview
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    result={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'mode':mode,'checks':[],
            'business_database_used':False,'synthetic_only':True,'qt_scale':__import__('os').environ.get('QT_SCALE_FACTOR','1')}
    failures=[];keep={};dialogs=[];keyboard=[]
    def check(value,caption):
        result['checks'].append({'name':caption,'passed':bool(value)})
        if not value:raise AssertionError(caption)
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path)
                if value.startswith('/'):value=value[1:]
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside test folder')
    sys.addaudithook(audit)
    class Guard:
        accepting=True
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):self.accepting=False
        def close(self):pass
    class MemoryRun:
        value=None
        def read(self):return self.value
        def write(self,value):self.value=value
    def key(control,code,modifier=Qt.KeyboardModifier.NoModifier):
        send_ready_key(app,control,code,modifier,check,keyboard)
    def active(d):
        d.show();d.raise_();d.activateWindow()
        check(QTest.qWaitForWindowActive(d,3000),'dialog ready for real keyboard input')
        app.processEvents()
        check(app.activeWindow() is d and app.activeModalWidget() in (None,d),'editor remains active after event processing')
    def dispose(d):
        d.done(QDialog.DialogCode.Rejected);d.deleteLater();dialogs.remove(d);app.processEvents()
    def observe(composition,guard):
        def drive():
            try:
                owner=composition.shipping;w=owner.workspace;store=composition.store
                wait_startup_backup(app,composition)
                check(True,'real startup backup completed before input test')
                composition.reveal_shipping();w.clock=lambda:datetime(2034,6,21,10)
                w.day.setDate(QDate(2034,6,21))
                old=store.save(Shipment(customer='합성 기존 거래처',shipping_company='jiwoo',loading_place='충북 음성군 선택 주소',
                    vehicle='1톤 카고',dispatch_note='직접 선택할 운송 조건'))
                d=ShipmentEditor(store,Shipment(shipping_company='jiwoo',request_date='2034-06-21',items=[Item('SyntheticA','2','박스')]),owner);dialogs.append(d);active(d)
                before=store.connection.total_changes
                check(not d.inputs['customer'].text() and not d.loading.value(),'history does not auto-fill new shipment or unknown dates')
                d.assistance.buttons['customer'].menu().actions()[0].trigger()
                check(d.inputs['customer'].text()==old.customer and not d.inputs['loading_place'].text(),'explicit history choice affects one field only')
                d.inputs['customer'].setFocus();key(d.inputs['customer'],Qt.Key.Key_Tab)
                check(app.focusWidget() is d.inputs['recipient'],'native customer to recipient Tab')
                key(d.focusWidget(),Qt.Key.Key_2,Qt.KeyboardModifier.AltModifier)
                check(d.tabs.currentIndex()==1,'Alt+2 opens items without scrolling')
                d.items.setCurrentCell(0,1);d.items.setFocus()
                key(d.items,Qt.Key.Key_Delete,Qt.KeyboardModifier.AltModifier)
                check(d.items.rowCount()==0,'keyboard removes selected item')
                d.undo_item_button.click();check(d.value().items==[Item('SyntheticA','2','박스')],'item undo restores all saved columns')
                d.items.setCurrentCell(0,1);d.items.editItem(d.items.item(0,1));edit=d.focusWidget()
                key(edit,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier);QTest.keyClicks(edit,'123')
                check(store.connection.total_changes==before,'input actions do not write DB before Save')
                key(edit,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier);app.processEvents()
                manual=d.saved
                check(manual is not None and manual.items[0].quantity=='123','Ctrl+S commits active quantity and saves')
                check(not manual.loading_date and not manual.loading_time and not manual.unloading_date,'unknown schedules stay unknown after save')
                dispose(d)
                d=ShipmentEditor(store,store.get(manual.id),owner);dialogs.append(d);active(d)
                d.grab().save(str(root/'manual-editor.png'))
                d.inputs['recipient'].setText('저장 전 수정')
                answer=QTimer(d);answer.setInterval(20)
                def cancel_close():
                    modal=QApplication.activeModalWidget()
                    if isinstance(modal,QMessageBox) and modal.isVisible():
                        control=modal.button(QMessageBox.StandardButton.Cancel)
                        if control is not None and control.isVisible():
                            answer.stop();QTest.mouseClick(control,Qt.MouseButton.LeftButton)
                answer.timeout.connect(cancel_close);answer.start()
                try:d.reject()
                finally:answer.stop()
                check(d.isVisible() and d.inputs['recipient'].text()=='저장 전 수정' and not store.get(manual.id).recipient,'Cancel close preserves unsaved input without DB write')
                d.loading.known.setChecked(True);d.loading.day.setDate(QDate(2034,6,21))
                d.loading.time_known.setChecked(True);d.loading.time.setTime(QTime(14,30))
                d.assistance.save();edited=d.saved
                check(edited is not None and edited.loading_date=='2034-06-21' and edited.loading_time=='14:30','existing shipment schedule and recipient save through original editor')
                check(store.history(manual.id) and not edited.unloading_date,'edit history persists and untouched unknown date remains unknown')
                dispose(d)
                packet=synthetic_packet();d=RequestReview(store,packet,owner);dialogs.append(d);active(d)
                nav=d.review_assistance;view=d.evidence.view;before=store.connection.total_changes
                check(len(d.value().items)==2 and d.inputs['recipient'].text()=='합성수신','automatic classification fills two items and fields')
                check(any('신뢰도' in nav.issues.itemText(i) for i in range(nav.issues.count())),'low-confidence source is in review queue')
                view.select([0]);selected=set(view.selected);nav.focus('recipient')
                check(nav.markers and view.selected==selected,'field highlight is separate from original copy selection')
                d.inputs['recipient'].setText('검수 수정값')
                check('수정값' in nav.comparison.toPlainText() and '합성수신' in nav.comparison.toPlainText(),'edited value and raw OCR are displayed separately')
                view.setFocus();index=next(i for i,v in enumerate(view.words) if v.text=='SyntheticB');view.select([index])
                check(d.items.currentRow()==1 and view.hasFocus(),'source item selects correct item row and preserves source Copy focus')
                d.evidence.copy_selection()
                end=__import__('time').monotonic()+3
                while QApplication.clipboard().text()!='SyntheticB' and __import__('time').monotonic()<end:app.processEvents()
                check(QApplication.clipboard().text()=='SyntheticB','source selection still copies raw OCR')
                d.tabs.setCurrentIndex(0);d.inputs['customer'].setFocus();state=asdict(d.value())
                key(d.inputs['customer'],Qt.Key.Key_F6);app.processEvents()
                check(asdict(d.value())==state and not d.assignments,'F6 moves between checks without accepting or filling values')
                check(store.connection.total_changes==before and d.packet==packet,'review navigation preserves original and DB')
                nav.focus('recipient')
                for width in (1000,740):
                    area=d.screen().availableGeometry();d.resize(min(width,area.width()-24),min(820,area.height()-48));app.processEvents()
                    check(d.frameGeometry().width()<=area.width() and d.review_splitter.width()<=d.width(),f'review fits available screen at {width}')
                    check(d.save_button.isVisible() and d.evidence.view.viewport().width()>100 and d.editor_layout.scroll.viewport().width()>100,f'source and form usable at {width}')
                    d.grab().save(str(root/f'review-{width}.png'))
                    check(d.evidence.view.viewport().height()>=120 and d.editor_layout.scroll.horizontalScrollBar().maximum()==0,
                        f'readable source height and no horizontal form clipping at {width}: {d.evidence.view.viewport().height()}, {d.editor_layout.scroll.horizontalScrollBar().maximum()}')
                d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'));d.save();saved=d.saved
                check(saved is not None and saved.recipient=='검수 수정값','review saves explicitly edited value')
                archive=store.request_evidence(saved.id)
                check(archive['classification']['proposed']['recipient']=='합성수신' and archive['packet'].sources[0].data==packet.sources[0].data,'saved request bytes and initial proposal preserved')
                dispose(d);w.focus_registered(saved);app.processEvents()
                check(w.selected_id==saved.id and len(w.dashboard.cards)==6 and w.dashboard.cards['all'].value.text()=='2건','registered request returns to six-card calendar')
                from PySide6.QtWidgets import QLabel
                title=w.detail.findChild(QLabel,'detailCustomer')
                check(title is not None and title.font().pixelSize()==56,'rendered approved 56px customer heading retained')
                keep['id']=saved.id
            except Exception as exc:failures.append(type(exc).__name__+': '+str(exc))
            finally:
                for d in list(dialogs):dispose(d)
                composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        namespace='InputQA-'+uuid4().hex[:12],enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False,
        journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',
        startup_manager=WindowsStartup(backend=MemoryRun()))
    if keep:
        store=ShippingStore(root/'test.sqlite3')
        try:check(store.get(keep['id']).recipient=='검수 수정값' and store.has_request(keep['id']),'edited values and request accessible after reopen')
        finally:store.close()
    result.update(passed=code==0 and not failures,errors=failures,keyboard_observations=keyboard)
    (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
