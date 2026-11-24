"""Shared required-field behavior over existing formats; synthetic stores only."""
from contextlib import closing
import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint,QRect
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from pallet_ui import AJEditor
from shipping_store import ShippingStore
from uni_data.reference_data import MASTER_FIELDS
from uni_data.catalog_data import PRODUCT_FIELDS
from uni_data.pallets.documents import AJ_FIELDS,AJ_REQUIRED


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def customer(s):
    return s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 고객',business_number='0000000000'),state='ready')


@pytest.mark.parametrize('missing',['address','contact','phone'])
def test_place_partial_ready_and_reopen_without_inventing_a_name(qapp,tmp_path,missing):
    path=tmp_path/'synthetic.db'
    with closing(ShippingStore(path)) as s:
        c=customer(s);d=ReferenceEditor(s,'places',customer_id=c['id'])
        for k,v in dict(address='합성 시험로 1',contact='합성 담당',phone='000-0000').items():
            if k!=missing:d.inputs[k].setText(v)
        assert d.state.currentData()=='draft' and not d.state.isEnabled()
        assert '*' not in d.field_labels['name'].text()
        assert all('#B42318' in d.field_labels[k].text() for k in ('customer_id','address','contact','phone'))
        d.save();saved=d.saved;assert saved['state']=='draft';d.deleteLater()
        e=ReferenceEditor(s,'places',saved);e.inputs[missing].setText('합성 보완')
        assert e.state.currentData()=='ready';e.save();saved=e.saved
        assert saved['name']=='' and len(s.references.history('places',saved['id']))==2
        e.deleteLater();qapp.processEvents()
    with closing(ShippingStore(path)) as s:assert s.references.get('places',saved['id'])==saved


def test_legacy_company_exception_does_not_create_a_new_requirement(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=ReferenceEditor(s,'companies',s.references.get('companies','jiwoo'))
        assert '*' not in d.field_labels['business_number'].text() and d.state.currentData()=='ready'
        d.done(0);d.deleteLater();qapp.processEvents()


def test_product_and_zero_price_use_only_existing_required_fields(qapp,tmp_path):
    path=tmp_path/'synthetic.db'
    with closing(ShippingStore(path)) as s:
        d=CatalogEditor(s,'products');d.inputs['spec'].setText('합성 규격')
        assert d.state.currentData()=='draft';d.save();p=d.saved;assert p['state']=='draft';d.deleteLater()
        d=CatalogEditor(s,'products',p);d.inputs['name'].setText('합성 제품')
        assert d.state.currentData()=='ready' and '*' not in d.field_labels['loading'].text()
        d.save();p=d.saved;d.deleteLater();c=customer(s)
        d=CatalogEditor(s,'prices');d.inputs['customer_id'].setCurrentIndex(d.inputs['customer_id'].findData(c['id']))
        d.inputs['product_id'].setCurrentIndex(d.inputs['product_id'].findData(p['id']));d.inputs['note'].setText('합성 근거')
        assert d.state.currentData()=='draft';d.save();price=d.saved;assert price['state']=='draft';d.deleteLater()
        d=CatalogEditor(s,'prices',price);d.inputs['amount'].setText('0')
        assert d.state.currentData()=='ready';d.save();price=d.saved
        assert price['amount']=='0' and price['state']=='ready';d.deleteLater();qapp.processEvents()
    with closing(ShippingStore(path)) as s:assert s.catalog.get('prices',price['id'])==price


@pytest.mark.parametrize('missing',AJ_REQUIRED)
def test_aj_each_missing_required_value_stays_draft_without_completion(qapp,tmp_path,monkeypatch,missing):
    import pallet_ui
    monkeypatch.setattr(pallet_ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=AJEditor(s);d.company.setCurrentIndex(d.company.findData('jiwoo'))
        v=dict(number='합성',pallet_type='AJ',sent_day='2026-11-23',quantity='12',direction='출고',sender='합성 발송',destination='합성 수신')
        for k,value in v.items():
            if k!=missing:d.inputs[k].setText(value)
        assert d.state.currentData()=='draft' and '#B42318' in d.field_labels[missing].text()
        d.save();assert d.saved['state']=='draft' and d.saved['review'] is None and d.saved['actual'] is None
        assert not s.movements.list() and not s.pallets.entries()
        d.done(0);d.deleteLater();qapp.processEvents()


def test_missing_place_or_price_parent_is_not_fabricated(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=ReferenceEditor(s,'places');d.inputs['memo'].setText('연결 전 합성 메모');d.save()
        assert d.saved is None and d.state.currentData()=='draft' and not s.references.list('places')
        d.done(0);d.deleteLater()
        d=CatalogEditor(s,'prices');d.inputs['note'].setText('연결 전 합성 근거');d.save()
        assert d.saved is None and d.state.currentData()=='draft' and not s.catalog.list('prices')
        d.done(0);d.deleteLater();qapp.processEvents()


def test_aj_partial_correction_keeps_previous_review_actual_and_revision(qapp,tmp_path,monkeypatch):
    import pallet_ui
    monkeypatch.setattr(pallet_ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        fields=dict(number='합성 전표',pallet_type='AJ',sent_day='2026-11-23',quantity='12',direction='출고',sender='합성 발송',destination='합성 도착')
        record=s.pallets.save_document(fields,company_id='jiwoo',state='ready')
        record=s.pallets.confirm_document(record['id'],record['revision'],'12')
        record=s.pallets.confirm_document(record['id'],record['revision'],'12',actual=True,effective_day='2026-11-23',note='합성 실제 확인')
        previous=s.connection.execute('SELECT payload_json FROM pallet_aj_revisions WHERE document_id=? AND revision=?',(record['id'],record['revision'])).fetchone()[0]
        d=AJEditor(s,record);d.inputs['quantity'].clear();d.why.setText('합성 수량 재확인')
        assert d.state.currentData()=='draft';d.save();saved=d.saved
        assert saved['state']=='draft' and saved['review']==record['review'] and saved['actual']==record['actual']
        assert s.connection.execute('SELECT payload_json FROM pallet_aj_revisions WHERE document_id=? AND revision=?',(record['id'],record['revision'])).fetchone()[0]==previous
        assert any('재확인' in message for message in s.pallets.document_health(saved))
        assert not s.movements.list()
        d.done(0);d.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('kind',['companies','customers','places','products','prices','aj'])
def test_required_forms_visible_controls_and_fixed_save(qapp,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        if kind in ('companies','customers','places'):d=ReferenceEditor(s,kind)
        elif kind in ('products','prices'):d=CatalogEditor(s,kind)
        else:d=AJEditor(s)
        try:
            d.show();d.activateWindow();qapp.processEvents();assert QTest.qWaitForWindowExposed(d)
            assert d.save_button.isVisible() and d.rect().contains(QRect(d.save_button.mapTo(d,QPoint()),d.save_button.size()))
            if qapp.platformName()=='windows':assert d.screen().availableGeometry().contains(d.frameGeometry())
            assert not d.state.isEnabled() and d.state.currentData()=='draft'
            assert d.grab().save(str(tmp_path/(kind+'-required.png')))
        finally:d.done(0);d.deleteLater();qapp.processEvents()
