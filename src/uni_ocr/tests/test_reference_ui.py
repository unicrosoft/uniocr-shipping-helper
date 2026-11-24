"""Only explicit temporary stores and synthetic master/contact values."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import sqlite3

import pytest
from PySide6.QtWidgets import QApplication
from shipping_store import ShippingStore, Shipment
from uni_data.reference_data import MASTER_FIELDS
from reference_ui import ReferencePage, ReferenceEditor
from reference_selection import PlacePicker
from shipping_ui import ShipmentEditor


@pytest.fixture(scope='module')
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


def master(s, kind, **changes):
    values = dict.fromkeys(MASTER_FIELDS[kind], ''); values.update(changes)
    return s.references.save(kind, values, state='ready')


def fixture(s):
    company = master(s, 'companies', name='시험 업체', display_name='시험 출고사', business_number='1234567890')
    customer = master(s, 'customers', name='합성 거래처', business_number='1234567890')
    place = master(s, 'places', customer_id=customer['id'], name='제2물류동', address='합성시 시험로 20', contact='합성 담당', phone='010-0000-0000')
    return company, customer, place


def test_company_registration_partial_then_ready_and_invalid_number_protection(qapp, tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        d = ReferenceEditor(s, 'companies'); d.show(); qapp.processEvents()
        d.inputs['name'].setText('합성 업체'); d.inputs['display_name'].setText('합성 표기')
        assert d.state.currentData()=='draft' and not d.state.isEnabled()
        d.save();partial=d.saved;assert partial['state']=='draft'
        d.deleteLater();qapp.processEvents()
        d=ReferenceEditor(s,'companies',partial);d.show();d.inputs['business_number'].setText('123')
        d.save()
        assert d.saved is None and d.inputs['name'].text() == '합성 업체'
        d.inputs['business_number'].setText('123-45-67890'); d.save()
        assert d.saved and d.saved['business_number'] == '123-45-67890'
        d.deleteLater(); qapp.processEvents()


def test_duplicate_draft_warning_and_ready_conflict_preserve_input(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        _,customer,_=fixture(s)
        d=ReferenceEditor(s,'customers');d.show()
        d.inputs['memo'].setText('동일 번호 임시');d.inputs['business_number'].setText(customer['business_number']);qapp.processEvents()
        assert d.duplicate_notice.isVisible() and '다른 거래처 1건' in d.duplicate_notice.text()
        d.save();saved=d.saved;assert saved and saved['state']=='draft'
        d.deleteLater();qapp.processEvents()
        page=ReferencePage(s);page.kind.setCurrentIndex(page.kind.findData('customers'));page.reload(select=saved['id'])
        assert '사업자번호 중복' in page.table.item(page.table.currentRow(),1).text()
        assert customer['name'] in page.detail.toPlainText()
        d=ReferenceEditor(s,'customers',saved);d.inputs['name'].setText('동일 번호 검수')
        assert d.state.currentData()=='ready' and not d.state.isEnabled()
        before='\n'.join(s.connection.iterdump());d.save()
        assert d.saved is None and '같은 사업자번호' in d.notice.text() and d.inputs['name'].text()=='동일 번호 검수'
        assert '\n'.join(s.connection.iterdump())==before
        d.done(0);d.deleteLater();page.close();page.deleteLater();qapp.processEvents()


def test_ready_transition_with_other_draft_requires_explicit_confirmation(qapp,tmp_path,monkeypatch):
    import reference_ui
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        values=dict.fromkeys(MASTER_FIELDS['customers'],'');values.update(name='첫 임시',business_number='1234567890')
        first=s.references.save('customers',values)
        values['name']='다른 임시';other=s.references.save('customers',values)
        d=ReferenceEditor(s,'customers',first)
        assert d.state.currentData()=='ready' and not d.state.isEnabled()
        before='\n'.join(s.connection.iterdump());questions=[]
        monkeypatch.setattr(reference_ui,'confirm',lambda *a:questions.append(a) or False)
        d.save();assert questions and d.saved is None and '\n'.join(s.connection.iterdump())==before
        monkeypatch.setattr(reference_ui,'confirm',lambda *a:True)
        d.save();assert d.saved['state']=='ready' and s.references.get('customers',other['id'])==other
        d.deleteLater();qapp.processEvents()


def test_nameless_place_is_selected_by_exact_address(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        _,customer,place=fixture(s)
        values={k:place[k] for k in MASTER_FIELDS['places']};values['name']=''
        place=s.references.save('places',values,identifier=place['id'],revision=place['revision'])
        editor=ShipmentEditor(s,Shipment(customer='입력 전',shipping_company='jiwoo'));pick=PlacePicker(editor)
        try:
            pick.customer.setCurrentIndex(pick.customer.findData(customer['id']))
            index=pick.place.findData(place['id']);pick.place.setCurrentIndex(index)
            assert pick.place.itemText(index)==place['address']
            assert '납품 장소: '+place['address'] in pick.preview.text()
            assert '납품 장소: 미선택' not in pick.preview.text()
        finally:pick.done(0);pick.deleteLater();editor.done(0);editor.deleteLater();qapp.processEvents()


def test_unsaved_close_cancel_keeps_input(qapp, tmp_path, monkeypatch):
    import reference_ui
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        d = ReferenceEditor(s, 'customers'); d.show(); d.inputs['name'].setText('미저장 합성')
        monkeypatch.setattr(reference_ui, 'confirm', lambda *a: False)
        d.reject(); assert d.isVisible() and d.inputs['name'].text() == '미저장 합성'
        assert not s.references.list('customers')
        monkeypatch.setattr(reference_ui, 'confirm', lambda *a: True)
        d.reject(); d.deleteLater(); qapp.processEvents()


def test_equal_customer_names_are_distinguished_by_number(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        _, customer, _ = fixture(s)
        other=master(s,'customers',name=customer['name'],business_number='1111111111')
        editor=ShipmentEditor(s,Shipment(customer='입력 전',shipping_company='jiwoo'))
        picker=PlacePicker(editor)
        try:
            assert customer['business_number'] in picker.customer.itemText(picker.customer.findData(customer['id']))
            assert other['business_number'] in picker.customer.itemText(picker.customer.findData(other['id']))
            picker.customer.setCurrentIndex(picker.customer.findData(other['id']))
            assert picker.candidate()['customer_id']==other['id']
            assert not s.list()
        finally:picker.done(0);picker.deleteLater();editor.done(0);editor.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('size',[(640,480),(1920,1009)])
def test_page_action_bounds(qapp,tmp_path,size):
    from PySide6.QtCore import QRect,QPoint
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        p=ReferencePage(s);p.resize(*size);p.show();qapp.processEvents()
        try:
            assert (p.width(),p.height())==size
            for control in (p.add,p.edit_button,p.place_button,p.active_button,p.history_button):
                assert p.rect().contains(QRect(control.mapTo(p,QPoint()),control.size()))
                assert control.width()>=control.fontMetrics().horizontalAdvance(control.text())+(control.iconSize().width()+8 if not control.icon().isNull() else 0)+24
        finally:p.close();p.deleteLater();qapp.processEvents()


def test_page_search_uses_ids_and_places_survive_toggle(qapp, tmp_path, monkeypatch):
    import reference_ui
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        _, customer, place = fixture(s)
        p = ReferencePage(s); p.resize(1200, 800); p.show()
        p.kind.setCurrentIndex(p.kind.findData('customers')); p.query.setText('합성'); qapp.processEvents()
        assert p.selected_id == customer['id'] and '제2물류동' in p.detail.toPlainText()
        monkeypatch.setattr(reference_ui, 'confirm', lambda *a: True)
        p.toggle(); assert s.references.get('customers', customer['id'])['active'] == 0
        assert s.references.get('places', place['id'])['address'] == place['address']
        p.toggle(); assert s.references.get('customers', customer['id'])['active'] == 1
        p.query.setText('없는 합성값'); assert p.selected_id is None and not p.edit_button.isEnabled()
        p.close(); p.deleteLater(); qapp.processEvents()


def test_picker_apply_is_current_editor_only_and_not_db_save(qapp, tmp_path, monkeypatch):
    import reference_selection
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        company, customer, place = fixture(s)
        other = s.save(Shipment(customer='다른 출고', shipping_company='jiwoo'))
        d = ShipmentEditor(s, Shipment(customer='기존 입력', shipping_company=company['id']))
        d.show(); qapp.processEvents(); before = '\n'.join(s.connection.iterdump())
        pick = PlacePicker(d); pick.customer.setCurrentIndex(pick.customer.findData(customer['id']))
        assert pick.place.currentData() is None  # No first-place automatic assignment.
        pick.place.setCurrentIndex(pick.place.findData(place['id']))
        monkeypatch.setattr(reference_selection, 'confirm', lambda *a: False)
        pick.accept_selection(); assert d.inputs['customer'].text() == '기존 입력'
        monkeypatch.setattr(reference_selection, 'confirm', lambda *a: True)
        pick.accept_selection(); assert d.inputs['unloading_place'].text() == place['address']
        assert '\n'.join(s.connection.iterdump()) == before
        assert s.get(other.id).customer == '다른 출고'
        d.reference_phone.setText('010-1111-1111'); d.save()
        assert d.saved and d.saved.reference['place_id'] == place['id']
        assert d.saved.reference['phone'] == '010-1111-1111' and d.saved.recipient == ''
        assert s.references.get('places', place['id'])['phone'] == '010-0000-0000'
        pick.deleteLater(); d.deleteLater(); qapp.processEvents()


def test_unlink_preserves_values_and_no_writes_before_save(qapp, tmp_path, monkeypatch):
    import reference_selection
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        _, customer, place = fixture(s)
        r = Shipment(customer=customer['name'], shipping_company='jiwoo', unloading_place=place['address'])
        r.reference = s.references.select(r, customer_id=customer['id'], place_id=place['id']); r = s.save(r)
        d = ShipmentEditor(s, r); before = '\n'.join(s.connection.iterdump())
        monkeypatch.setattr(reference_selection, 'confirm', lambda *a: True)
        reference_selection.unlink(d)
        assert d.value().reference['customer_id'] is None
        assert d.value().unloading_place == place['address'] and d.value().reference['phone'] == place['phone']
        assert '\n'.join(s.connection.iterdump()) == before
        d.save(); assert s.get(r.id).reference['place_id'] is None
        d.deleteLater(); qapp.processEvents()


def test_new_company_query_and_jl_review_preserve_manual(tmp_path):
    from shipping_query import Inquiry, fetch
    from uni_data import jl_storage, jl_review
    from jl_dispatch import seed, text
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        company, customer, place = fixture(s)
        r = Shipment(customer=customer['name'], shipping_company=company['id'], dispatch_method='jl',
                     loading_date='2030-01-10', loading_time='11:00', loading_place='합성시 상차로 1', unloading_place=place['address'])
        r.reference = s.references.select(r, customer_id=customer['id'], place_id=place['id']); r = s.save(r)
        assert fetch(s, Inquiry(company=company['id']))['rows'][0]['inquiry_company'] == '시험 출고사'
        d = seed(r); d.vehicle='1톤 카고'; d.goods='합성 품목'; d.boxes='5'; d.payment='착불'; d.reference_fare='0'; d.special='없음'; d.include_company=True
        d.body=text(d,r.shipping_company,companies=s.company_choices(r))
        assert '시험 출고사' in d.body and d.destination_phone == place['phone']
        r, rev = jl_storage.save_draft(s, r, d, 0)
        rr = jl_review.save(s, r, d, 0, manual=True)
        original = jl_review.read(s,r.id)[0]
        r.reference['phone']='010-1111-1111'; r=s.save(r)
        assert jl_review.read(s,r.id)[0] == original  # No rewrite on shipment change/read.
        delta=jl_review.changes(original['saved_basis'],jl_review.basis(r,d))
        assert any('연락처' in value for value in delta)
        assert jl_review.read(s,r.id)[0]['manual']['body'] == d.body


def test_legacy_restore_preserves_masters_and_never_relinks(tmp_path):
    from qa_company import remove_reference_profile_for_legacy
    from uni_data.reference_restore import prepare_legacy_reference_restore
    current = tmp_path/'current.sqlite3'; prepared = tmp_path/'old.sqlite3'
    with closing(ShippingStore(current)) as s:
        _, customer, place = fixture(s)
        masters = {k:s.references.list(k) for k in MASTER_FIELDS}
    with closing(ShippingStore(prepared)) as s:
        r=s.save(Shipment(customer=customer['name'],shipping_company='jiwoo',unloading_place=place['address']))
        remove_reference_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=7');s.connection.commit()
    assert prepare_legacy_reference_restore(prepared,current)
    with closing(ShippingStore(prepared)) as s:
        assert {k:s.references.list(k) for k in MASTER_FIELDS} == masters
        assert s.get(r.id).reference['customer_id'] is None and s.get(r.id).reference['place_id'] is None


def test_contract1_confirmed_basis_survives_generated_save(tmp_path):
    from uni_data import jl_review, jl_storage
    from jl_dispatch import Draft
    import json
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        r=s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',dispatch_method='jl'))
        d=Draft(body='수기 원문 보존')
        basis=jl_review.basis(r,d)
        for key in ('company_name','destination_phone','destination_contact'):basis['shipment'].pop(key)
        value=jl_review.empty();value.update(manual=asdict(d),saved_basis=deepcopy(basis),review_basis=deepcopy(basis),review_body=d.body)
        jl_storage.event(s,r.id,jl_review.ACTION,{},value)
        before_events=[dict(e) for e in s.connection.execute('SELECT * FROM jl_events')]
        old,rev=jl_review.read(s,r.id)
        assert [dict(e) for e in s.connection.execute('SELECT * FROM jl_events')]==before_events
        assert not jl_review.changes(old['review_basis'],jl_review.basis(r,d))
        jl_review.save(s,r,d,rev)
        result,_=jl_review.read(s,r.id)
        assert result['contract']==2 and result['manual']==asdict(d) and result['review_basis']==basis


def test_preupgrade_full_backup_failure_prevents_transition(tmp_path,monkeypatch):
    from qa_company import remove_reference_profile_for_legacy
    from shipping_launch import DatabaseChoice, backup_before_upgrade, open_repository
    from workspace_backup.format import targets, read_archive, identity, NAMES
    from workspace_backup.service import WorkspaceBackups
    path=tmp_path/'s.sqlite3'
    with closing(ShippingStore(path)) as s:
        s.save(Shipment(customer='합성 이전 기록',shipping_company='jiwoo'))
        remove_reference_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=7');s.connection.commit()
    paths=targets(path,tmp_path/'journal.sqlite3',tmp_path/'calendar.sqlite3',tmp_path/'settings.ini')
    choice=DatabaseChoice(path,upgrade=True);original=path.read_bytes()
    with monkeypatch.context() as m:
        m.setattr(WorkspaceBackups,'create',lambda *a,**k:(_ for _ in ()).throw(RuntimeError('synthetic failure')))
        with pytest.raises(RuntimeError):backup_before_upgrade(choice,paths)
    assert path.read_bytes()==original
    point=backup_before_upgrade(choice,paths);assert point
    assert path.read_bytes()==original  # Preparing the backup must not migrate the source.
    checked=tmp_path/'verified-preupgrade';checked.mkdir()
    manifest=read_archive(point,checked,expected_identity=identity(paths))
    assert manifest['files']['shipping'] is not None
    with closing(sqlite3.connect((checked/NAMES['shipping']).resolve().as_uri()+'?mode=ro',uri=True)) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==7
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert c.execute('SELECT customer FROM shipments').fetchall()==[('합성 이전 기록',)]
    with closing(open_repository(choice)) as s:
        assert s.migration_backup.is_file() and s.connection.execute('PRAGMA user_version').fetchone()[0]==13
        assert s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not s.connection.execute('PRAGMA foreign_key_check').fetchall()
        assert [r['customer'] for r in s.list()]==['합성 이전 기록']
        assert not s.movements.list()
        with closing(sqlite3.connect(s.migration_backup.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            assert c.execute('PRAGMA user_version').fetchone()[0]==7
            assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
            assert c.execute('SELECT customer FROM shipments').fetchall()==[('합성 이전 기록',)]
