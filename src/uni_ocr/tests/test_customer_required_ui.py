"""Customer registration state is a proposal until explicit save; synthetic only."""
from contextlib import closing
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from reference_ui import ReferenceEditor
from shipping_store import ShippingStore, Shipment, ShippingError
from uni_data.reference_data import MASTER_FIELDS, ReferenceStore


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


def values(**changes):
    return dict.fromkeys(MASTER_FIELDS['customers'],'') | changes


def close(d,qapp):
    d.done(0);d.deleteLater();qapp.processEvents()


def test_required_stars_and_automatic_readonly_state(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        d=ReferenceEditor(store,'customers');d.show();qapp.processEvents()
        try:
            for key in ('name','business_number'):
                caption=d.field_labels[key]
                assert caption.textFormat()==Qt.TextFormat.RichText
                assert '*' in caption.text() and '#B42318' in caption.text()
                assert '필수' in d.inputs[key].accessibleName()
            for key in ('phone','memo','related_record'):
                assert '*' not in d.field_labels[key].text()
            assert not d.state.isEnabled() and d.state.currentData()=='draft'
            assert '자동' in d.state.accessibleName()
            assert d.grab().save(str(tmp_path/'customer-empty.png'))
            d.inputs['name'].setText('합성 거래처');d.inputs['business_number'].setText('123-45-67890')
            qapp.processEvents();assert d.state.currentData()=='ready'
            assert d.grab().save(str(tmp_path/'customer-ready.png'))
        finally:close(d,qapp)


@pytest.mark.parametrize('missing',['name','business_number'])
def test_live_state_uses_required_fields_and_never_writes_on_typing(qapp,tmp_path,missing):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        d=ReferenceEditor(store,'customers');before=store.connection.serialize()
        try:
            d.inputs['name'].setText('합성 거래처');d.inputs['business_number'].setText('1234567890')
            assert d.state.currentData()=='ready'
            d.inputs[missing].setText(' \t ');assert d.state.currentData()=='draft'
            d.inputs['memo'].setText('합성 참고');assert d.state.currentData()=='draft'
            assert store.connection.serialize()==before
        finally:close(d,qapp)


def test_partial_save_then_fill_and_reopen_preserves_revisions(qapp,tmp_path):
    path=tmp_path/'synthetic.sqlite3'
    with closing(ShippingStore(path)) as store:
        d=ReferenceEditor(store,'customers');d.inputs['name'].setText('합성 거래처');d.save()
        record=d.saved;assert record['state']=='draft' and record['revision']==1
        close(d,qapp)
    with closing(ShippingStore(path)) as store:
        d=ReferenceEditor(store,'customers',store.references.get('customers',record['id']))
        d.inputs['business_number'].setText('123-45-67890');assert d.state.currentData()=='ready'
        assert store.references.get('customers',record['id'])['state']=='draft'
        d.save();assert d.saved['state']=='ready' and d.saved['revision']==2
        close(d,qapp)
    with closing(ShippingStore(path)) as store:
        assert store.references.get('customers',record['id'])['state']=='ready'
        assert len(store.references.history('customers',record['id']))==2
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==13


def test_opening_complete_old_draft_is_not_a_write_or_unsaved_edit(qapp,tmp_path,monkeypatch):
    import reference_ui
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        record=store.references.save('customers',values(name='합성 기존 임시',business_number='1234567890'))
        before=store.connection.serialize();d=ReferenceEditor(store,'customers',record)
        assert d.state.currentData()=='ready' and store.connection.serialize()==before
        def no_prompt(*_):raise AssertionError('Opening a form is not an unsaved user edit')
        monkeypatch.setattr(reference_ui,'confirm',no_prompt)
        d.reject();assert store.connection.serialize()==before
        close(d,qapp)


def test_clearing_required_field_saves_draft_without_touching_linked_shipment(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        customer=store.references.save('customers',values(name='합성 거래처',business_number='1234567890'),state='ready')
        shipment=Shipment(customer=customer['name'],shipping_company='jiwoo')
        shipment.reference=store.references.select(shipment,customer_id=customer['id'])
        shipment=store.save(shipment);before=store.get(shipment.id)
        d=ReferenceEditor(store,'customers',customer);d.inputs['business_number'].clear()
        assert d.state.currentData()=='draft';d.save();assert d.saved['state']=='draft'
        assert store.get(shipment.id)==before
        assert len(store.references.history('customers',customer['id']))==2
        close(d,qapp)


def test_empty_and_invalid_business_number_keep_existing_validation(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        d=ReferenceEditor(store,'customers');d.save()
        assert d.saved is None and '저장할 내용' in d.notice.text()
        d.inputs['name'].setText('합성 거래처');d.inputs['business_number'].setText('123')
        assert d.state.currentData()=='ready'  # Filled fields still require the existing save validation.
        before=store.connection.serialize();d.save()
        assert d.saved is None and '10자리' in d.notice.text()
        assert store.connection.serialize()==before and d.inputs['business_number'].text()=='123'
        close(d,qapp)


def test_save_error_keeps_input_and_previous_record(qapp,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        record=store.references.save('customers',values(name='합성 임시'))
        d=ReferenceEditor(store,'customers',record);d.inputs['business_number'].setText('1234567890')
        before=store.connection.serialize()
        def failure(*_,**__):raise ShippingError('합성 쓰기 실패')
        with monkeypatch.context() as m:
            m.setattr(ReferenceStore,'save',failure);d.save()
        assert d.saved is None and '합성 쓰기 실패' in d.notice.text()
        assert d.inputs['business_number'].text()=='1234567890' and d.state.currentData()=='ready'
        assert store.connection.serialize()==before
        d.save();assert d.saved['state']=='ready'
        close(d,qapp)


def test_company_form_now_uses_the_same_automatic_selection(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.sqlite3')) as store:
        d=ReferenceEditor(store,'companies');assert not d.state.isEnabled()
        d.inputs['name'].setText('합성 업체');d.inputs['display_name'].setText('합성 표기');d.inputs['business_number'].setText('1234567890')
        assert d.state.currentData()=='ready';close(d,qapp)
