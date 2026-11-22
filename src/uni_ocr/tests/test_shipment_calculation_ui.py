"""Existing editor and catalog, isolated synthetic paths only."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication,QWidget,QMessageBox
from PySide6.QtTest import QTest
from shipping_store import ShippingStore, Shipment, Item
from shipping_ui import ShipmentEditor, history_text
from shipment_calculation_ui import ProductPicker, PriceComparison, PlanAdjustment
from uni_data.catalog_data import PRODUCT_FIELDS,PRICE_FIELDS
from uni_data.reference_data import MASTER_FIELDS
from uni_data import shipment_calculation as calc


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def seed(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 거래처',business_number='0000000000'),state='ready')
    p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name='합성 A',spec='6.5온스',unit='박스',loading='40'),state='ready')
    price=s.catalog.save('prices',dict(customer_id=c['id'],product_id=p['id'],amount='15000',tax='unknown',note=''),state='ready',expected=(c['revision'],p['revision']))
    r=Shipment(customer=c['name'],shipping_company='jiwoo',items=[Item('원문 A','65','박스','원래 규격')],special='원문 보존')
    r.reference=s.references.select(r,customer_id=c['id'])
    return r,c,p,price


def choose_via_dialog(editor):
    def apply():
        d=QApplication.activeModalWidget();assert isinstance(d,ProductPicker)
        assert d.list.currentRow()==-1 and not d.apply_button.isEnabled()
        d.list.setCurrentCell(0,0);d.apply_button.click()
    QTimer.singleShot(0,apply);editor.calculation_panel.choose()


def test_selection_calculation_save_reopen_and_no_business_completion(qapp,tmp_path):
    path=tmp_path/'s.db';parent=QWidget();parent.setProperty('shippingDesignEnabled',True)
    with closing(ShippingStore(path)) as s:
        r,c,p,price=seed(s);e=ShipmentEditor(s,r,parent);e.show();e.tabs.setCurrentIndex(1);qapp.processEvents()
        original=asdict(r);assert e.value().calculation is None and e.initial==asdict(e.value())
        choose_via_dialog(e);assert not s.list() and r.items[0].name=='원문 A'
        assert e.value().items[0].quantity=='65' and e.value().items[0].unit=='박스'
        panel=e.calculation_panel;assert panel.unit_price.text()=='15000'
        panel.confirm_button.click();assert not s.list()
        assert calc.summary(e.value().calculation,c['id'])['groups']=={'unknown':'975000'}
        e.save_button.click();saved=e.saved;assert saved is not None
        assert all(t.state=='pending' for t in saved.tasks) and asdict(r)==original
        assert saved.special=='원문 보존' and '품목 계산 변경' in history_text(s.history(saved.id))
        expected=asdict(saved)
    with closing(ShippingStore(path)) as s:
        assert asdict(s.get(saved.id))==expected
        reopened=ShipmentEditor(s,s.get(saved.id),parent)
        assert reopened.value().calculation==expected['calculation'] and reopened.initial==asdict(reopened.value())
        reopened.accept()


def test_price_comparison_does_not_save_or_overwrite_manual_amount(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,price=seed(s);e=ShipmentEditor(s,r);choose_via_dialog(e);panel=e.calculation_panel
        panel.unit_price.setText('14000');panel.amount.setText('900000');panel.note.setText('수기 유지');panel.manual.setChecked(True);panel.confirm();e.save();saved=e.saved
        s.catalog.save('prices',{f:price[f] for f in PRICE_FIELDS}|dict(amount='20000'),identifier=price['id'],revision=1,state='ready',expected=(c['revision'],p['revision']))
        e=ShipmentEditor(s,s.get(saved.id));panel=e.calculation_panel;before=asdict(s.get(saved.id));assert panel.unit_price.text()=='14000'
        d=PriceComparison(panel);assert d.take.isEnabled();d.take.click();panel.refresh()
        assert panel.unit_price.text()=='20000' and panel.amount.text()=='900000' and asdict(s.get(saved.id))==before
        panel.confirm();assert asdict(s.get(saved.id))==before;e.save()
        assert e.saved.calculation['lines'][0]['applied']['final']=='900000'


def test_undo_preserves_line_key_and_pending_memo_save_failure(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,_=seed(s);e=ShipmentEditor(s,r);choose_via_dialog(e);panel=e.calculation_panel
        panel.note.setText('미저장 메모');pending=deepcopy(e.value().calculation['lines'][0])
        e.remove_item();assert not e.value().calculation['lines'];e.assistance.restore_item()
        assert e.value().calculation['lines'][0]==pending
        e.items.item(0,1).setText('70');assert panel.note.text()=='미저장 메모'
        s.connection.execute("CREATE TRIGGER fail_save BEFORE INSERT ON shipment_calculations BEGIN SELECT RAISE(ABORT,'synthetic'); END");s.connection.commit()
        e.save();assert e.saved is None and '저장' in e.error.text() and panel.note.text()=='미저장 메모' and not s.list()
        e.accept()


def test_cancel_selection_and_unsaved_reject_keep_draft(qapp,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,*_=seed(s);e=ShipmentEditor(s,r);before=asdict(e.value());d=ProductPicker(e.calculation_panel)
        d.list.setCurrentCell(0,0);d.reject();assert asdict(e.value())==before
        e.calculation_panel.note.setText('보호 메모');e.show();monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Cancel)
        e.reject();assert e.isVisible() and e.calculation_panel.note.text()=='보호 메모'
        assert not s.list();e.accept()


def test_quantity_unknown_and_customer_change_do_not_reuse_price(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,_=seed(s);e=ShipmentEditor(s,r);choose_via_dialog(e);panel=e.calculation_panel;panel.confirm()
        old=deepcopy(panel.current()['applied']);e.items.item(0,1).setText('2박스+낱개3');panel.confirm()
        assert panel.current()['applied']==old and e.value().items[0].quantity=='2박스+낱개3'
        e.items.item(0,1).setText('65')
        other=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='다른 합성',business_number='1111111111'),state='ready')
        e.reference_value=s.references.select(e.value(),customer_id=other['id']);panel.refresh()
        assert '거래처 변경' in panel.status.text();panel.confirm();assert panel.current()['applied']==old
        panel.manual.setChecked(True);panel.confirm();assert panel.current()['applied']['customer_id']==other['id'] and panel.current()['binding']['price'] is None
        e.accept()


def test_price_refresh_ignores_unrelated_product_revision(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,price=seed(s);e=ShipmentEditor(s,r);choose_via_dialog(e);e.calculation_panel.confirm();e.save()
        source=deepcopy(e.saved.calculation)
        s.catalog.save('products',{f:p[f] for f in PRODUCT_FIELDS}|dict(memo='업무 메모만 변경'),identifier=p['id'],revision=1,state='ready')
        e=ShipmentEditor(s,s.get(e.saved.id));d=PriceComparison(e.calculation_panel)
        assert d.take.isEnabled() and e.value().calculation==source
        d.reject();e.accept()


def test_long_pending_note_is_not_truncated_when_saved_and_reopened(qapp,tmp_path):
    path=tmp_path/'s.db';note='합성 긴 메모 '*5000
    with closing(ShippingStore(path)) as s:
        r,*_=seed(s);e=ShipmentEditor(s,r);e.calculation_panel.note.setText(note)
        assert e.calculation_panel.note.text()==note;e.save();identifier=e.saved.id
    with closing(ShippingStore(path)) as s:
        e=ShipmentEditor(s,s.get(identifier));assert e.calculation_panel.note.text()==note
        assert e.initial==asdict(e.value());e.accept()


def test_embedded_review_form_retains_host_owned_window_size(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,*_=seed(s);e=ShipmentEditor(s,r,grouped=False);e.resize(1000,750);e.show();qapp.processEvents()
        previous=e.size();e.tabs.setCurrentIndex(1);qapp.processEvents()
        assert e.size()==previous and not e.calculation_panel.expand_editor
        e.accept()


def test_product_choice_keeps_existing_origin_hint_notifications(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,_=seed(s)
        s.catalog.save('products',{f:p[f] for f in PRODUCT_FIELDS}|dict(name='합성 상조용품'),identifier=p['id'],revision=1,state='ready')
        e=ShipmentEditor(s,r);events=[];e.items.cellChanged.connect(lambda row,col:events.append((row,col)))
        choose_via_dialog(e)
        assert '상조용품' in e.editor_layout.origin_hint.text() and '신내로' in e.editor_layout.origin_hint.text()
        assert (0,0) in events and (0,3) in events
        assert e.inputs['loading_place'].text()=='' and e.value().items[0].quantity=='65'
        assert e.value().calculation['lines'][0]['item']['specification']=='6.5온스'
        e.accept()


def test_long_preparation_note_and_product_preview_stay_accessible(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,p,_=seed(s);e=ShipmentEditor(s,r);choose_via_dialog(e);e.calculation_panel.confirm()
        note='합성 준비 메모 '*5000
        payload=e.calculation_panel.value();calc.set_plan(payload,2,0,note);e.calculation_panel.plan=payload['plan']
        d=PlanAdjustment(e.calculation_panel);assert d.note.text()==note and d.values()==d.initial;d.reject()
        d=ProductPicker(e.calculation_panel);d.show();qapp.processEvents()
        d.compare.setText('아주 긴 제품·규격 비교 '*5000);qapp.processEvents()
        assert d.height()<=d.screen().availableGeometry().height()-24
        assert 0<=d.apply_button.mapTo(d,d.apply_button.rect().topLeft()).y()<d.height()
        assert d.compare.text().endswith('규격 비교 ');d.reject();e.accept()
