"""Synthetic-only DB8 reference lifecycle, migration, and transaction regressions."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import json
import sqlite3

import pytest
from uni_data.shipping_store import ShippingStore, Shipment, Item, ShippingError
from uni_data.reference_data import MASTER_FIELDS, SCHEMA, company_label


def save_master(store, kind, *, state='ready', **values):
    data = dict.fromkeys(MASTER_FIELDS[kind], '')
    data.update(values)
    return store.references.save(kind, data, state=state)


def customer_place(store):
    customer = save_master(store, 'customers', name='합성 거래처', business_number='123-45-67890')
    place = save_master(store, 'places', customer_id=customer['id'], name='제2창고',
                        address='합성시 시험로 100', contact='합성 담당자', phone='010-0000-0000')
    return customer, place


def old7(path):
    s = ShippingStore(path)
    r = s.save(Shipment(customer='원래 거래처', shipping_company='jiwoo', recipient='원래 수신인',
                        unloading_place='원래 장소', items=[Item('원문 품목', '1O', '박스')]))
    from conftest import remove_reference_extension
    remove_reference_extension(s.connection)
    s.connection.execute('PRAGMA user_version=7'); s.connection.commit()
    old = '\n'.join(s.connection.iterdump()); s.close()
    return r, old


def test_upgrade_keeps_old_values_and_backup(tmp_path):
    path = tmp_path/'synthetic.sqlite3'; record, old = old7(path)
    with ShippingStore(path) if hasattr(ShippingStore, '__enter__') else closing(ShippingStore(path)) as s:
        assert s.connection.execute('PRAGMA user_version').fetchone()[0] ==11
        assert s.migration_backup.is_file()
        with closing(sqlite3.connect(s.migration_backup)) as c:
            assert '\n'.join(c.iterdump()) == old
        saved = s.get(record.id)
        assert saved.customer == record.customer and saved.recipient == record.recipient
        assert saved.items == record.items and saved.version == record.version
        assert saved.reference['customer_id'] is None and saved.reference['phone'] == ''
        assert saved.reference['company_name'] == '(주)지우'
        assert len(s.history(record.id)) == 1
        assert not s.references.list('customers') and not s.references.list('places')


def test_backup_failure_leaves_db7(tmp_path, monkeypatch):
    path = tmp_path/'synthetic.sqlite3'; _, old = old7(path)
    def fail(*a, **k): raise ShippingError('합성 백업 실패')
    monkeypatch.setattr(ShippingStore, 'backup', fail)
    with pytest.raises(ShippingError): ShippingStore(path)
    with closing(sqlite3.connect(path)) as c:
        assert '\n'.join(c.iterdump()) == old


def test_db8_ddl_failure_rolls_back_and_retains_backup(tmp_path, monkeypatch):
    from uni_data import reference_data
    path=tmp_path/'s.sqlite3';_,old=old7(path);before=path.read_bytes()
    def fail(c):
        c.execute('CREATE TABLE reference_partial(value TEXT)')
        raise ShippingError('합성 전환 실패')
    monkeypatch.setattr(reference_data,'create_schema',fail)
    with pytest.raises(ShippingError):ShippingStore(path)
    assert path.read_bytes()==before
    copies=list(tmp_path.glob('before-reference-v8-*.sqlite3'));assert len(copies)==1
    with closing(sqlite3.connect(copies[0])) as c:assert '\n'.join(c.iterdump())==old


def test_company_requires_number_and_legacy_still_selectable(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        with pytest.raises(ShippingError, match='필수정보'):
            save_master(s, 'companies', name='합성 업체', display_name='합성 업체')
        draft = save_master(s, 'companies', state='draft', name='임시 업체')
        assert draft['id'] not in s.company_choices(selectable=True)
        assert s.company_choices()[draft['id']] == '임시 업체'
        company = save_master(s, 'companies', name='합성 업체', display_name='합성 출고 회사', business_number='123-45-67890')
        record = s.save(Shipment(customer='합성 고객', shipping_company=company['id']))
        assert company_label(record) == '합성 출고 회사'
        assert s.get(record.id).shipping_company == company['id']
        assert s.save(Shipment(customer='기존 회사', shipping_company='jiwoo'))
        with pytest.raises(ShippingError): s.save(Shipment(customer='임의 회사', shipping_company='arbitrary'))


def test_multiple_places_snapshots_override_and_reopen(tmp_path):
    path = tmp_path/'s.sqlite3'
    with closing(ShippingStore(path)) as s:
        customer, place = customer_place(s)
        second = save_master(s, 'places', customer_id=customer['id'], address='다른 창고', contact='합성 담당', phone='02-000-0000')
        assert len(s.references.list('places', customer_id=customer['id'])) == 2
        record = Shipment(customer=customer['name'], shipping_company='jiwoo', recipient='수신인 별개', unloading_place=place['address'])
        record.reference = s.references.select(record, customer_id=customer['id'], place_id=place['id'])
        record.reference['phone'] = '010-1111-1111'
        record = s.save(record)
        values = {f: place[f] for f in MASTER_FIELDS['places']}; values['phone'] = '010-2222-2222'
        s.references.save('places', values, identifier=place['id'], revision=place['revision'])
        assert s.get(record.id).reference['phone'] == '010-1111-1111'
        assert s.get(record.id).reference['selected_phone'] == '010-0000-0000'
        assert s.get(record.id).recipient == '수신인 별개'
    with closing(ShippingStore(path)) as s:
        assert s.get(record.id).reference == record.reference
        assert s.get(record.id).reference['place_id'] != second['id']


def test_wrong_customer_and_stale_selection_refused(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        customer, place = customer_place(s)
        other = save_master(s, 'customers', name='다른 합성 거래처', business_number='9876543210')
        record = Shipment(customer=customer['name'], shipping_company='jiwoo')
        with pytest.raises(ShippingError): s.references.select(record, customer_id=other['id'], place_id=place['id'])
        record.reference = s.references.select(record, customer_id=customer['id'], place_id=place['id'])
        values = {f: customer[f] for f in MASTER_FIELDS['customers']}; values['name'] = '변경된 이름'
        s.references.save('customers', values, identifier=customer['id'], revision=customer['revision'])
        with pytest.raises(ShippingError, match='변경'):
            s.save(record)
        assert record.version == 0 and not s.list()


def test_duplicate_number_drafts_and_conflict(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        customer, _ = customer_place(s)
        with pytest.raises(ShippingError, match='같은 사업자번호'):
            save_master(s, 'customers', name='다른 표기', business_number='1234567890')
        draft = save_master(s, 'customers', state='draft', name='미확인')
        assert draft['state'] == 'draft'
        duplicate=save_master(s,'customers',state='draft',name='동일 번호 임시',business_number='1234567890')
        assert [r['id'] for r in s.references.customer_number_matches('123-45-67890',exclude=duplicate['id'])]==[customer['id']]
        assert not s.references.customer_number_matches('미확인 번호')
        before='\n'.join(s.connection.iterdump())
        with pytest.raises(ShippingError,match='같은 사업자번호'):
            s.references.save('customers',{k:duplicate[k] for k in MASTER_FIELDS['customers']},identifier=duplicate['id'],revision=1,state='ready')
        assert '\n'.join(s.connection.iterdump())==before
        values = {f: customer[f] for f in MASTER_FIELDS['customers']}
        s.references.save('customers', values, identifier=customer['id'], revision=1, active=False)
        with pytest.raises(ShippingError, match='다른 창'):
            s.references.save('customers', values, identifier=customer['id'], revision=1)
        latest = s.references.get('customers', customer['id'])
        s.references.save('customers', values, identifier=latest['id'], revision=latest['revision'], active=True)


def test_reference_write_failure_rolls_back_shipment_and_history(tmp_path, monkeypatch):
    from uni_data import reference_data
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        record = s.save(Shipment(customer='원래', shipping_company='jiwoo'))
        before = '\n'.join(s.connection.iterdump())
        modified = deepcopy(record); modified.customer = '수정'
        def fail(*a): raise ShippingError('합성 연결 쓰기 실패')
        monkeypatch.setattr(reference_data, 'write_snapshot', fail)
        with pytest.raises(ShippingError): s.save(modified)
        assert '\n'.join(s.connection.iterdump()) == before
        assert modified.version == record.version


def test_company_rename_inactive_preserves_shipment(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        company = save_master(s, 'companies', name='합성 회사', display_name='원래 회사명', business_number='1234567890')
        record = s.save(Shipment(customer='합성', shipping_company=company['id']))
        values = {f: company[f] for f in MASTER_FIELDS['companies']}; values['display_name'] = '변경 회사명'
        s.references.save('companies', values, identifier=company['id'], revision=1, active=False)
        assert company_label(s.get(record.id)) == '원래 회사명'
        record.memo = '무관한 수정'
        assert company_label(s.save(record)) == '원래 회사명'
        with pytest.raises(ShippingError): s.save(Shipment(customer='새 선택', shipping_company=company['id']))


def test_noop_and_failed_master_transaction(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        customer, _ = customer_place(s)
        before = '\n'.join(s.connection.iterdump())
        values = {f: customer[f] for f in MASTER_FIELDS['customers']}
        assert s.references.save('customers', values, identifier=customer['id'], revision=1) == customer
        assert '\n'.join(s.connection.iterdump()) == before
        s.connection.execute("CREATE TRIGGER reference_failure BEFORE INSERT ON reference_events BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        before = '\n'.join(s.connection.iterdump())
        with pytest.raises(ShippingError): save_master(s, 'customers', state='draft', name='실패 자료')
        assert '\n'.join(s.connection.iterdump()) == before


def test_company_selection_revision_and_customer_deactivation(tmp_path):
    from uni_data.reference_data import select_company
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        company=save_master(s,'companies',name='합성 회사',display_name='합성 표기',business_number='1234567890')
        r=Shipment(customer='합성',shipping_company=company['id']);r.reference=select_company(s,None,company['id'])
        values={k:company[k] for k in MASTER_FIELDS['companies']};values['display_name']='수정 합성 표기'
        s.references.save('companies',values,identifier=company['id'],revision=1)
        with pytest.raises(ShippingError,match='변경'):s.save(r)
        customer,place=customer_place(s)
        s.references.save('customers',{k:customer[k] for k in MASTER_FIELDS['customers']},identifier=customer['id'],revision=1,active=False)
        # Deactivation remains available after the parent was deactivated.
        result=s.references.save('places',{k:place[k] for k in MASTER_FIELDS['places']},identifier=place['id'],revision=1,active=False)
        assert result['active']==0


def test_source_snapshot_cannot_be_rewritten_as_shipment_override(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        customer, place = customer_place(s)
        record = Shipment(customer=customer['name'],shipping_company='jiwoo',unloading_place=place['address'])
        record.reference = s.references.select(record,customer_id=customer['id'],place_id=place['id'])
        record = s.save(record)
        before = '\n'.join(s.connection.iterdump())
        for key in ('customer_name','place_name','place_address','selected_contact','selected_phone'):
            changed = deepcopy(record); changed.reference[key] = '사용자가 덮어쓴 원본 근거'
            with pytest.raises(ShippingError,match='근거'):s.save(changed)
            assert '\n'.join(s.connection.iterdump()) == before
        record.customer = '이번 출고에서 수정'; record.reference['phone'] = '010-1111-1111'
        assert s.save(record).reference['selected_phone'] == place['phone']


def test_corrupt_history_is_reported_without_modifying_records(tmp_path):
    with closing(ShippingStore(tmp_path/'s.sqlite3')) as s:
        customer, _ = customer_place(s)
        s.connection.execute("UPDATE reference_events SET after_json='[]' WHERE kind='customers'");s.connection.commit()
        before='\n'.join(s.connection.iterdump())
        with pytest.raises(ShippingError,match='변경 이력'):s.references.history('customers',customer['id'])
        assert '\n'.join(s.connection.iterdump())==before
