from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLineEdit,QApplication
from shipping_store import Shipment,ShippingStore
from shipping_ui import ShipmentEditor
from editor_verification import settle
from test_app import qapp


@pytest.fixture
def editors(qapp,tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    record=store.save(synthetic_company(Shipment(customer='합성 거래처',recipient='합성 수신인')))
    editor=selected_review(ShipmentEditor(store,record));editor.show();settle(qapp)
    other=QDialog();layout=QVBoxLayout(other);other.input=QLineEdit('합성 입력');layout.addWidget(other.input)
    other.show();other.raise_();other.activateWindow();other.input.setFocus();settle(qapp)
    try:yield store,record,editor,other
    finally:other.done(0);editor.done(0);other.deleteLater();editor.deleteLater();settle(qapp);store.close()


def test_inactive_editor_reproduces_false_global_failure_while_local_tab_order_is_correct(qapp,editors):
    store,record,editor,other=editors
    assert qapp.activeWindow() is other and qapp.focusWidget() is other.input
    editor.inputs['customer'].setFocus()
    QTest.keyClick(editor.inputs['customer'],Qt.Key.Key_Tab)
    assert editor.focusWidget() is editor.inputs['recipient']
    assert qapp.focusWidget() is other.input and qapp.focusWidget() is not editor.inputs['recipient']
    assert store.get(record.id)==record and asdict(editor.value())==asdict(record)


def test_inactive_editor_is_prepared_before_sending_one_tab(qapp,editors):
    from editor_keyboard_verification import prepare,tab
    store,record,editor,other=editors;observations=[];checks=[]
    prepare(qapp,editor,editor.inputs['customer'],observations)
    tab(qapp,editor,editor.inputs['recipient'],lambda value,label:checks.append((value,label)),observations,'customer to recipient')
    assert checks==[(True,'customer to recipient')]
    assert qapp.activeWindow() is editor and qapp.focusWidget() is editor.inputs['recipient']
    assert any(s['stage']=='ready' and s['focus_expected'] and s['active_editor'] for s in observations)
    assert store.get(record.id)==record


def test_denied_activation_times_out_before_sending_tab_and_retains_input(qapp,editors,monkeypatch):
    import editor_keyboard_verification as keyboard
    store,record,editor,other=editors;observations=[]
    editor.inputs['customer'].setText('저장하지 않은 합성 입력')
    monkeypatch.setattr(keyboard,'activate',lambda dialog:None)
    with pytest.raises(AssertionError,match='ready'):
        keyboard.prepare(qapp,editor,editor.inputs['customer'],observations,timeout_ms=30)
    assert qapp.focusWidget() is other.input and observations[-1]['stage']=='readiness_failed'
    assert editor.inputs['customer'].text()=='저장하지 않은 합성 입력' and store.get(record.id)==record


def test_real_tab_order_regression_fails_without_retry_or_repair(qapp,editors):
    from editor_keyboard_verification import prepare,tab
    store,record,editor,other=editors;observations=[]
    prepare(qapp,editor,editor.inputs['customer'],observations)
    from PySide6.QtWidgets import QWidget
    QWidget.setTabOrder(editor.inputs['customer'],editor.request_date.known)
    def check(value,label):assert value,label
    with pytest.raises(AssertionError,match='customer to recipient'):
        tab(qapp,editor,editor.inputs['recipient'],check,observations,'customer to recipient')
    assert qapp.focusWidget() is editor.request_date.known
    assert observations[-1]['stage']=='tab_after' and not observations[-1]['focus_expected']
    assert store.get(record.id)==record


def test_hidden_source_and_competing_modal_are_reported_before_key_delivery(qapp,editors):
    from editor_keyboard_verification import prepare
    store,record,editor,other=editors;observations=[]
    editor.inputs['customer'].hide()
    with pytest.raises(AssertionError,match='visible'):prepare(qapp,editor,editor.inputs['customer'],observations)
    editor.inputs['customer'].show();other.setWindowModality(Qt.WindowModality.ApplicationModal);other.hide();other.show();settle(qapp)
    with pytest.raises(AssertionError,match='modal'):prepare(qapp,editor,editor.inputs['customer'],observations)
    assert store.get(record.id)==record


def test_focus_loss_after_readiness_fails_before_delivering_key(qapp,editors):
    from editor_keyboard_verification import prepare,tab
    store,record,editor,other=editors;observations=[]
    prepare(qapp,editor,editor.inputs['customer'],observations)
    other.raise_();other.activateWindow();other.input.setFocus();settle(qapp)
    with pytest.raises(AssertionError,match='focus lost'):
        tab(qapp,editor,editor.inputs['recipient'],lambda value,label:None,observations,'customer to recipient')
    assert qapp.focusWidget() is other.input and editor.focusWidget() is editor.inputs['customer']
    assert observations[-1]['stage']=='tab_before' and store.get(record.id)==record


def test_focus_diagnostics_never_include_field_values(qapp,editors):
    from editor_keyboard_verification import prepare,tab
    store,record,editor,other=editors;observations=[]
    prepare(qapp,editor,editor.inputs['customer'],observations)
    tab(qapp,editor,editor.inputs['recipient'],lambda value,label:None,observations,'customer to recipient')
    import json
    text=json.dumps(observations,ensure_ascii=False)
    assert record.customer not in text and record.recipient not in text and other.input.text() not in text
    assert observations[-1]['stage']=='tab_after' and observations[-1]['focus_expected']
