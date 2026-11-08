"""Opt-in native controlled reproduction, no business DB or arbitrary user-input logging."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import json
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QDialog,QVBoxLayout,QLineEdit,QWidget
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment
from shipping_ui import ShipmentEditor
from editor_verification import settle
import editor_keyboard_verification as keyboard


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);store=None;editor=other=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[],
        'keyboard_observations':[],'controlled_legacy_failures':0,'historical_cause_confirmed':False}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        store=ShippingStore(root/'synthetic.sqlite3')
        record=store.save(synthetic_company(Shipment(customer='합성 거래처',recipient='합성 수신인')))
        before='\n'.join(store.connection.iterdump());editor=selected_review(ShipmentEditor(store,record));editor.show();settle(app)
        other=QDialog();other.setWindowTitle('합성 포커스 확인');layout=QVBoxLayout(other)
        field=QLineEdit('합성 입력');layout.addWidget(field)
        def other_active():
            other.show();other.raise_();other.activateWindow();field.setFocus();settle(app)
            check(app.activeWindow() is other and app.focusWidget() is field,'controlled other window is active')
        for i in range(3):
            other_active();editor.inputs['customer'].setFocus()
            QTest.keyClick(editor.inputs['customer'],Qt.Key.Key_Tab)
            report['keyboard_observations'].append(keyboard.snapshot(app,editor,editor.inputs['recipient'],'legacy_after_'+str(i)))
            check(editor.focusWidget() is editor.inputs['recipient'],'unchanged editor local Tab order remains correct')
            check(app.focusWidget() is field,'legacy global-focus assertion reproduces false failure while inactive')
            report['controlled_legacy_failures']+=1
            keyboard.prepare(app,editor,editor.inputs['customer'],report['keyboard_observations'])
            keyboard.tab(app,editor,editor.inputs['recipient'],check,report['keyboard_observations'],'prepared native customer-to-recipient Tab succeeds')
            check(asdict(editor.value())==asdict(record),'activation and Tab never edit shipment fields')
        other_active();original=keyboard.activate
        try:
            keyboard.activate=lambda dialog:None
            try:keyboard.prepare(app,editor,editor.inputs['customer'],report['keyboard_observations'],timeout_ms=30)
            except AssertionError as exc:
                check('not ready' in str(exc),'denied activation fails at readiness instead of masking a Tab failure')
                report['readiness_timeout_detected']=True
            else:raise AssertionError('denied activation was accepted')
            check(app.focusWidget() is field and editor.focusWidget() is editor.inputs['customer'],'denied activation sends no Tab and leaves current input alone')
        finally:keyboard.activate=original
        keyboard.prepare(app,editor,editor.inputs['customer'],report['keyboard_observations'])
        QWidget.setTabOrder(editor.inputs['customer'],editor.request_date.known)
        try:
            keyboard.tab(app,editor,editor.inputs['recipient'],lambda value,label:check(value,label),report['keyboard_observations'],'injected wrong Tab order')
        except AssertionError:
            check(app.focusWidget() is editor.request_date.known,'real wrong Tab order is rejected without retry or automatic repair')
            report['injected_order_failure_detected']=True
        else:raise AssertionError('wrong Tab order was accepted')
        check('\n'.join(store.connection.iterdump())==before and store.get(record.id)==record,'all controlled tests preserve complete synthetic DB and history')
        check(all(record.customer not in str(s) and record.recipient not in str(s) for s in report['keyboard_observations']),'focus observations contain no field text')
        report['screen_ratio']=editor.devicePixelRatioF();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if other is not None:other.done(0)
        if editor is not None:editor.done(0)
        if store is not None:store.close()
        (root/'editor-focus-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
