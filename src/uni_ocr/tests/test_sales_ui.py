"""Synthetic actual sales screens; retained values, errors and explicit operations."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication
from shipping_store import ShippingStore,Shipment,Item,ShippingError
from uni_data.reference_data import MASTER_FIELDS
from uni_data import shipment_calculation as calc
import sales_ui as ui


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance()or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def seed(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 판매 거래처',business_number='0000000000'),state='ready')
    r=Shipment(customer=c['name'],shipping_company='jiwoo',loading_date='2026-11-24',unloading_date='2026-11-25',items=[Item('합성 종이컵','65','박스','6.5온스','품목 원문')],memo='출고 원문 보존')
    r.reference=s.references.select(r,customer_id=c['id']);l=calc.new_line(r.items[0])
    calc.confirm(l,c['id'],dict(unit_price='14000',manual_amount='900000',tax='unknown',note='수기 금액 보존',manual_confirm=True),customer={k:c[k]for k in calc.CUSTOMER})
    r.calculation=dict(version=1,lines=[l],plan=None);r=s.save(r)
    return r,c


def ready(d):
    d.known.setChecked(True);d.day.setDate(QDate(2026,11,22))


def test_actual_draft_manual_day_confirmation_and_restart(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True);path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path))as s:
        r,c=seed(s);original=asdict(r);history=s.history(r.id)
        d=ui.SalesEditor(s,s.sales.candidate(r.id));d.show();assert not d.known.isChecked()and not d.confirm_button.isEnabled()
        d.memo.setPlainText('판매 검수 메모');d.save(False);draft=d.saved;assert draft and not draft['value']['day']
        d=ui.SalesEditor(s,draft['value'],record=draft);d.show();ready(d);assert d.confirm_button.isEnabled();d.save(True);sale=d.saved
        assert sale['value']['lines'][0]['calculated']=='910000'and sale['value']['lines'][0]['final']=='900000'
        assert asdict(s.get(r.id))==original and s.history(r.id)==history
    with closing(ShippingStore(path))as s:assert s.sales.get(sale['id'])==sale


def test_dirty_protection_and_failed_save_keeps_every_input(qapp,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);d=ui.SalesEditor(s,s.sales.candidate(r.id));d.show();ready(d);d.memo.setPlainText('보호할 메모');d.inputs[0]['manual_amount'].setText('123456')
        monkeypatch.setattr(ui,'confirm',lambda *a:False);d.reject();assert d.isVisible()and d.memo.toPlainText()=='보호할 메모'
        monkeypatch.setattr(ui,'confirm',lambda *a:True)
        with monkeypatch.context()as m:
            m.setattr(s.sales.__class__,'save',lambda *a,**k:(_ for _ in()).throw(ShippingError('합성 저장 실패')))
            d.save(True);assert d.isVisible()and d.inputs[0]['manual_amount'].text()=='123456'and not s.sales.linked(r.id)
        d.save(True);assert d.saved['value']['lines'][0]['final']=='123456'


def test_cancel_same_record_recheck_reason_and_source_values(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['day']='2026-11-22';a=s.sales.save(v,confirm=True);cancelled=s.sales.cancel(a['id'],1,'합성 취소')
        d=ui.SalesEditor(s,cancelled['value'],record=cancelled,reopen=True);d.show();d.why.setText('같은 출고 재대조');assert not d.confirm_button.isEnabled()
        d.recheck();assert d.confirm_button.isEnabled();d.save(True)
        assert d.saved['id']==a['id']and len(s.sales.history(a['id']))==3 and s.sales.history(a['id'])[1]['action']=='취소'
        assert s.get(r.id)==r


def test_whole_items_missing_values_draft_and_source_picker_no_auto_selection(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r=s.save(Shipment(customer='합성 미연결',shipping_company='jiwoo',items=[Item('확인필요','1O','박스'),Item('두번째','2','개')]))
        picker=ui.SourcePicker(s);picker.show();assert picker.list.currentRow()==-1 and not picker.take.isEnabled()
        picker.list.setCurrentCell(0,0);picker.choose();assert picker.selected and len(picker.selected['lines'])==2
        d=ui.SalesEditor(s,picker.selected);d.show();ready(d);assert not d.confirm_button.isEnabled()and len(d.inputs)==2;d.save(False)
        assert d.saved['value']['lines'][0]['quantity']=='1O'
        picker=ui.SourcePicker(s);picker.list.setCurrentCell(0,0);assert picker.take.text()=='기존 판매 기록 열기';picker.choose();assert picker.existing['id']==d.saved['id']


def test_page_company_tax_totals_filter_no_automatic_selection(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['day']='2026-11-22';a=s.sales.save(v,confirm=True)
        p=ui.SalesPage(s);p.day.setDate(QDate(2026,11,22));p.show();qapp.processEvents();assert p.list.rowCount()==1 and p.list.currentRow()==-1 and not p.edit.isEnabled()
        p.list.setCurrentCell(0,0);assert p.selected==a['id']and p.cancel_button.isEnabled()and '900000' in p.details.toPlainText()
        p.day.setDate(QDate(2026,11,23));assert p.list.rowCount()==0 and not p.selected
        p.all_days.setChecked(True);assert p.list.rowCount()==1 and '65박스' in p.summary.text()
        p.resize(640,600);qapp.processEvents();assert p.list.columnWidth(2)>=144
        p.query.setText('없는 거래처');p.timer.stop();p.reset();assert p.list.rowCount()==0
        p.close()


def test_recheck_never_overwrites_manual_values_or_forces_date(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);d=ui.SalesEditor(s,s.sales.candidate(r.id));d.inputs[0]['manual_amount'].setText('777777');d.recheck()
        assert d.value()['value']['lines'][0]['manual_amount']=='777777'and not d.known.isChecked()
        d.reload_source();assert d.inputs[0]['manual_amount'].text()=='900000'and not d.known.isChecked()
        d.done(0)


def test_inactive_master_blocks_new_not_corrections(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['day']='2026-11-22';a=s.sales.save(v,confirm=True)
        c=s.references.save('customers',{k:c[k]for k in MASTER_FIELDS['customers']},identifier=c['id'],revision=c['revision'],state='ready',active=False)
        d=ui.SalesEditor(s,a['value'],record=a);d.why.setText('과거 수기값 정정');d.inputs[0]['manual_amount'].setText('800000');assert d.confirm_button.isEnabled();d.save(True);assert d.saved
        b=s.sales.cancel(a['id'],2,'합성 취소');d=ui.SalesEditor(s,b['value'],record=b,reopen=True);d.why.setText('재확정 시도');d.recheck();assert not d.confirm_button.isEnabled();d.done(0)
