"""Opt-in grouped-editor QA with synthetic data only; never opens the default DB."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import Qt,QDate,QTime,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QMessageBox,QDialogButtonBox
from shipping_store import Shipment,ShippingStore,Item
from shipping_ui import ShipmentEditor
from shipment_editor_layout import ExpandedField
from editor_keyboard_verification import prepare,tab


def settle(app):
    for _ in range(3):app.processEvents();QTest.qWait(15)


def answer(app,choice,action):
    """Answer the actual discard message box, retaining a bounded failure path."""
    handled=[]
    timer=QTimer();timer.setInterval(15)
    def tick():
        modal=app.activeModalWidget()
        if isinstance(modal,QMessageBox):
            handled.append(True);timer.stop();modal.button(choice).click()
    timer.timeout.connect(tick);timer.start()
    escape=QTimer();escape.setSingleShot(True)
    escape.timeout.connect(lambda:app.activeModalWidget().reject() if isinstance(app.activeModalWidget(),QMessageBox) else None)
    escape.start(4000)
    try:action()
    finally:timer.stop();escape.stop()
    assert handled,'discard confirmation was displayed'


def wide_input(app,dialog,caption,text):
    handled=[];errors=[]
    timer=QTimer();timer.setInterval(15)
    def tick():
        editor=dialog.editor_layout.expanded_dialog
        if editor is None:return
        timer.stop()
        try:
            handled.append(True);editor.edit.setPlainText(text)
            QTest.mouseClick(editor.apply_button,Qt.MouseButton.LeftButton)
        except Exception as exc:errors.append(exc);editor.done(QDialog.DialogCode.Rejected)
    timer.timeout.connect(tick);timer.start()
    button=dialog.editor_layout.expansion_buttons[caption]
    dialog.editor_layout.scroll.ensureWidgetVisible(button);settle(app)
    try:QTest.mouseClick(button,Qt.MouseButton.LeftButton)
    finally:timer.stop()
    if errors:raise errors[0]
    assert handled,'wide-input button opens the field editor'


def exercise(app,store,root,check,part='all',*,observations=None):
    root=Path(root);dialogs=[]
    observations=observations if observations is not None else []
    def editor(record):
        d=selected_review(ShipmentEditor(store,record));dialogs.append(d);d.show();settle(app);return d
    try:
        original=store.save(synthetic_company(Shipment(customer='합성 거래처',recipient='가상 수신인',
            items=[Item('시험 품목','12','상자','가상 규격','품목 원문')],special='특이사항 <원문>\n보존',memo='기존 메모')))
        original.tasks[0].state='done';original=store.save(synthetic_company(original))
        before=asdict(original);history=store.history(original.id)
        d=editor(original);layout=d.editor_layout
        if part in ('all','layout'):
            check(d.initial==asdict(d.value()),'opening the grouped form is not a data edit')
            check(d.request_date.unknown_day.isVisible() and d.loading.unknown_day.isVisible() and not d.loading.day.isVisible(),
                  'unknown dates display a placeholder rather than today')
            check(d.loading.unknown_time.isVisible() and not d.loading.time.isVisible(),
                  'unknown times display a disabled placeholder')
            check(layout.sections['schedules'].isVisible() and not layout.sections['visit'].isVisible(),
                  'general shipments show loading and unloading without pickup warnings')
            check(d.height()<=d.screen().availableGeometry().height()-32,'default editor fits the available desktop height')
            for width,height in ((900,740),(640,480),(540,400),(900,740)):
                d.resize(min(width,d.screen().availableGeometry().width()-32),min(height,d.screen().availableGeometry().height()-48));settle(app)
                check(layout.scroll.horizontalScrollBar().maximum()==0,f'{width}: form has no horizontal clipping')
                for pair in layout.pairs:
                    if not pair.isVisible():continue
                    check(pair.rect().contains(pair.left.geometry()) and pair.rect().contains(pair.right.geometry()),
                          f'{width}: grouped columns fit their container')
                    check((pair.left.x()<pair.right.x() and pair.left.y()==pair.right.y()) if pair.two_columns
                          else pair.left.geometry().bottom()<pair.right.y(),f'{width}: columns reflow without overlap')
                footer=d.findChild(QDialogButtonBox)
                check(d.rect().contains(footer.geometry()) and not layout.scroll.isAncestorOf(d.save_button),
                      f'{width}: save and cancel stay outside the scrolling form')
                if part=='all':d.grab().save(str(root/f'editor-general-{width}.png'))
            # Exercise real Tab keys, including skipping disabled unknown-date inputs.
            prepare(app,d,d.inputs['customer'],observations)
            for expected,label in (
                (d.inputs['recipient'],'Tab moves from customer to recipient'),
                (d.request_date.known,'Tab moves to the request-date choice'),
                (d.shipping_company,'Tab reaches the explicit shipping company selection'),
                (d.dispatch_method,'Tab reaches the independent dispatch method'),
                (d.inputs['loading_place'],'Tab skips an unspecified disabled date'),
                (layout.expansion_buttons['상차지'],'Tab reaches the adjacent wide-address action'),
                (d.loading.known,'Tab resumes the loading schedule after the address action')):
                tab(app,d,expected,check,observations,label)
            check(asdict(d.value())==before,'resizing Tab traversal and placeholder display preserve all values')
        if part in ('all','roundtrip'):
            d.loading.known.setChecked(True);d.loading.day.setDate(QDate(2026,11,10))
            d.loading.time_known.setChecked(True);d.loading.time.setTime(QTime(13,20))
            d.unloading.known.setChecked(True);d.unloading.day.setDate(QDate(2026,11,11))
            d.unloading.time_known.setChecked(True);d.unloading.time.setTime(QTime(9,30))
            d.inputs['arrival_request'].setText('09:30까지 · 원문')
            d.urgent.setChecked(True)
            long_address='가상 시 가상 구 긴 도로 123 '+('긴 주소 ' * 24)
            wide_input(app,d,'상차지',long_address);settle(app)
            check(d.inputs['loading_place'].text()==long_address,'wide address editor applies the entire input')
            check(asdict(store.get(original.id))==before,'wide editor never writes the shipment before Save')
            expanded=ExpandedField(d.inputs['dispatch_note'],'배차 메모',d);dialogs.append(expanded)
            expanded.show();settle(app);expanded.edit.setPlainText('가'*32766+'😀');expanded.apply()
            check(expanded.isVisible() and d.inputs['dispatch_note'].text()==original.dispatch_note,
                  'overlong wide input stays open without silently truncating or replacing the original')
            check(expanded.edit.toPlainText()=='가'*32766+'😀','overlong pasted text remains available for correction')
            expanded.edit.setPlainText('첫째 줄\n둘째 줄 '+('가상 메모 '*20));expanded.apply()
            check(d.inputs['dispatch_note'].text().startswith('첫째 줄\n둘째 줄'),'multiline dispatch note is not truncated')
            d.save();saved=d.saved
            check(saved.loading_date=='2026-11-10' and saved.loading_time=='13:20' and saved.unloading_time=='09:30',
                  'specified dates and times persist through existing serialization')
            check(saved.request_date=='' and saved.urgent and saved.loading_place==long_address,
                  'saving other edits never confirms an unspecified request date')
            check(saved.items==original.items and saved.special==original.special and saved.memo==original.memo,
                  'items specifications notes and literal special text survive the grouped edit')
            check(saved.tasks==original.tasks,'existing task states IDs and completion times survive')
            d=editor(saved);check(asdict(d.value())==asdict(saved),'reopened general editor restores the entire record')
            prepare(app,d,d.loading.day,observations);d.loading.day.setCurrentSection(d.loading.day.Section.YearSection)
            for _ in range(2):
                tab(app,d,d.loading.day,check,observations,'Tab follows the native year month day sections in order')
            tab(app,d,d.loading.time_known,check,observations,'Tab from a specified loading date reaches its time choice')
            tab(app,d,d.loading.time,check,observations,'Tab reaches the specified loading time')
            d.status.setCurrentIndex(d.status.findData('cancelled'));settle(app)
            check(d.cancel_reason.property('cancelled') is True,'cancelled status visually emphasizes its reason')
            d.cancel_reason.setText('합성 취소 사유');d.save();cancelled=d.saved
            check(cancelled.status=='cancelled' and cancelled.cancel_reason=='합성 취소 사유','cancellation uses existing save and history')
            d=editor(cancelled);d.status.setCurrentIndex(d.status.findData('active'));d.save();restored=d.saved
            check(restored.status=='active' and len(store.history(original.id))>len(history),'restoration retains cancellation history')
            d=editor(restored);d.shipment_type.setCurrentIndex(d.shipment_type.findData('visit'));settle(app)
            check(d.editor_layout.sections['visit'].isVisible() and not d.editor_layout.sections['schedules'].isVisible(),
                  'pickup type prioritizes visit fields and hides irrelevant schedule inputs')
            check(not d.editor_layout.dispatch_fold.content.isVisible() and d.editor_layout.dispatch_fold.toggle.isVisible(),
                  'pickup transport information is collapsed and can be reopened')
            d.editor_layout.dispatch_fold.open();settle(app)
            check(d.transport.isVisible(),'existing transport fields remain accessible for pickup shipments')
            d.visit_date.known.setChecked(True);d.visit_date.day.setDate(QDate(2026,11,12))
            for clock,time in ((d.visit_start,QTime(13,0)),(d.visit_end,QTime(14,0))):
                clock.known.setChecked(True);clock.time.setTime(time)
            d.inputs['visit_place'].setText('가상 방문 장소');d.save();visiting=d.saved
            check(visiting.visit_date=='2026-11-12' and visiting.visit_start=='13:00' and visiting.visit_end=='14:00',
                  'visit date and both endpoints save independently')
            check(visiting.loading_date==restored.loading_date and visiting.unloading_date==restored.unloading_date,
                  'hidden general schedules are retained when changing type')
            check(next(t for t in visiting.tasks if t.title=='배차 접수').state=='na','existing pickup dispatch exception remains active')
            d=editor(visiting)
            if part=='all':d.grab().save(str(root/'editor-visit.png'))
            d.shipment_type.setCurrentIndex(d.shipment_type.findData('general'));d.save()
            check(d.saved.shipment_type=='general' and d.saved.visit_place=='가상 방문 장소','returning to general preserves pickup data')
            check(next(t for t in d.saved.tasks if t.title=='배차 접수').state=='pending','returning to general restores the previous dispatch state')
        if part in ('all','close'):
            saved=store.get(original.id);d=editor(saved);before_close=asdict(saved)
            expanded=ExpandedField(d.inputs['unloading_place'],'하차지',d);dialogs.append(expanded)
            expanded.show();settle(app);expanded.edit.setPlainText('아직 반영하지 않은 주소')
            answer(app,QMessageBox.StandardButton.Cancel,expanded.reject)
            check(expanded.isVisible() and d.inputs['unloading_place'].text()==saved.unloading_place,
                  'cancelling wide-input discard resumes editing without changing parent')
            answer(app,QMessageBox.StandardButton.Discard,expanded.close)
            check(not expanded.isVisible() and asdict(d.value())==before_close,'discarding wide input leaves the shipment untouched')
            d.inputs['customer'].setText('저장 전 변경')
            answer(app,QMessageBox.StandardButton.Cancel,d.close)
            check(d.isVisible(),'closing a dirty shipment prompts and Cancel keeps it open')
            answer(app,QMessageBox.StandardButton.Discard,d.close)
            check(not d.isVisible() and asdict(store.get(saved.id))==before_close,'discarding a shipment never autosaves')
        if part=='layout':check(asdict(store.get(original.id))==before and store.history(original.id)==history,'layout checks never write original data')
        return original.id
    finally:
        for d in reversed(dialogs):d.done(QDialog.DialogCode.Rejected);d.deleteLater()
        settle(app)


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);store=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[],'keyboard_observations':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        store=ShippingStore(root/'synthetic.sqlite3')
        identifier=exercise(app,store,root,check,observations=report['keyboard_observations'])
        expected=asdict(store.get(identifier));store.close();store=None
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'record':expected},ensure_ascii=False),encoding='utf-8')
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-editor-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        report['reopen']=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and report['reopen']['passed'],'fresh process restores all edited fields and task history')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if store is not None:store.close()
        (root/'editor-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);store=None;d=None;report={'passed':False,'checks':[]}
    try:
        store=ShippingStore(root/'synthetic.sqlite3');record=store.get(config['record']['id'])
        assert asdict(record)==config['record'];report['checks'].append('all fields and task times survive process restart')
        d=selected_review(ShipmentEditor(store,record));d.show();settle(app)
        assert asdict(d.value())==config['record'];report['checks'].append('grouped form restores all saved values without mutation')
        assert len(store.history(record.id))>=6;report['checks'].append('general cancellation restoration and pickup history remains available')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if d is not None:d.done(QDialog.DialogCode.Rejected)
        if store is not None:store.close()
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
