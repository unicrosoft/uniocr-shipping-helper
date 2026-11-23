"""DB9 synthetic-only tests: no Qt, OCR, business data or path discovery."""
from contextlib import closing
import json
import sqlite3

import pytest
from uni_data.shipping_store import ShippingStore, ShippingError, Shipment, Item, _check_database
from uni_data.catalog_data import PRODUCT_FIELDS, PRICE_FIELDS, TABLE_ORDER, number, validate_schema
from uni_data.reference_data import MASTER_FIELDS
from uni_data.reference_restore import prepare_legacy_reference_restore
from uni_data.api import Database, MigrationRequired


def product(s, **kw):
    values = dict.fromkeys(PRODUCT_FIELDS, '') | dict(name='합성 제품', unit='박스', loading='72') | kw
    return s.catalog.save('products', values, state='ready')


def customer(s):
    return s.references.save('customers', dict.fromkeys(MASTER_FIELDS['customers'], '') | dict(name='합성 거래처', business_number='000-00-00000'), state='ready')


def price(s, c, p, amount='15,000.125'):
    return s.catalog.save('prices', dict(customer_id=c['id'],product_id=p['id'],amount=amount,tax='unknown',note='합성 근거'),state='ready',expected=(c['revision'],p['revision']))


def strip_catalog(c):
    from conftest import remove_calculation_extension
    remove_calculation_extension(c)
    for table in reversed(TABLE_ORDER):c.execute('DROP TABLE '+table)
    c.execute('PRAGMA user_version=8');c.commit()


def test_product_loading_history_reopen_and_shipments_untouched(tmp_path):
    path=tmp_path/'test.db';s=ShippingStore(path)
    r=s.save(Shipment(customer='원문 고객',shipping_company='jiwoo',items=[Item('원문 품목','1O','박스')]))
    before=s.get(r.id);history=s.history(r.id)
    p=product(s, box_units='1,000');v={f:p[f] for f in PRODUCT_FIELDS};v['loading']=''
    p=s.catalog.save('products',v,identifier=p['id'],revision=1,state='ready',active=False)
    assert p['loading']=='' and p['active']==0 and len(s.catalog.history('products',p['id']))==2
    assert s.get(r.id)==before and s.history(r.id)==history
    s.close();s=ShippingStore(path)
    assert s.catalog.get('products',p['id'])==p
    assert s.connection.execute('PRAGMA foreign_key_check').fetchall()==[]
    s.close()


@pytest.mark.parametrize('value', ['', '0', '0.00', '15,000.125', '0001.200'])
def test_exact_numbers(value):
    assert number(value) == value.replace(',','').lstrip('0') if value.startswith('000') else number(value)==value.replace(',','')


@pytest.mark.parametrize('value', ['1O','1+2','1,00','-1','NaN','1e3','1 박스'])
def test_ambiguous_numbers_rejected(value):
    with pytest.raises(ShippingError):number(value)


def test_price_revision_duplicate_zero_and_history(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c=customer(s);p=product(s);v=price(s,c,p,'0')
        assert v['amount_decimal']=='0' and v['tax']=='unknown'
        assert s.catalog.issues(v)==[]
        with pytest.raises(ShippingError,match='현재 단가'):price(s,c,p)
        pv={f:p[f] for f in PRODUCT_FIELDS};pv['spec']='변경'
        s.catalog.save('products',pv,identifier=p['id'],revision=p['revision'],state='ready')
        assert s.catalog.issues(v)==['제품 정보 변경 · 재확인 필요']
        with pytest.raises(ShippingError,match='변경'):price(s,c,p)
        assert len(s.catalog.history('prices',v['id']))==1


def test_draft_and_ready_blank_zero_loading(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        with pytest.raises(ShippingError):product(s,loading='0')
        p=product(s,box_units='',loading='')
        assert p['loading']==''
        with pytest.raises(ShippingError):s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,''))
        d=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(memo='임시 메모'))
        assert d['state']=='draft'
        with pytest.raises(ShippingError):price(s,customer(s),p,'')


def test_upgrade_db8_backup_and_failure_rollback(tmp_path,monkeypatch):
    path=tmp_path/'s.db';s=ShippingStore(path);customer(s);strip_catalog(s.connection);s.close();before=path.read_bytes()
    with pytest.raises(MigrationRequired):Database(path)
    assert path.read_bytes()==before
    import uni_data.catalog_data as catalog
    create=catalog.create_schema
    def fail(c):
        create(c);raise ShippingError('합성 전환 실패')
    monkeypatch.setattr(catalog,'create_schema',fail)
    with pytest.raises(ShippingError):ShippingStore(path)
    with closing(sqlite3.connect(path)) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==8
        assert not c.execute("SELECT name FROM sqlite_master WHERE name='catalog_products'").fetchall()
    monkeypatch.setattr(catalog,'create_schema',create)
    with Database(path,upgrade=True) as db:
        assert db.metadata().version==13 and db.migration_backup.exists()
        with closing(sqlite3.connect(db.migration_backup)) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==8


def test_old8_restore_keeps_catalog_and_flags_absent_customer(tmp_path):
    path=tmp_path/'s.db';old=tmp_path/'old8.db'
    with closing(ShippingStore(old)) as s:strip_catalog(s.connection)
    with closing(ShippingStore(path)) as s:
        c=customer(s);p=product(s);v=price(s,c,p)
    assert prepare_legacy_reference_restore(old,path)
    with closing(ShippingStore(old)) as restored:
        assert restored.references.list('customers')==[]
        assert restored.catalog.get('prices',v['id'])==v
        assert restored.catalog.issues(v)==['거래처 연결 확인 필요']
        _check_database(restored.connection)
        with pytest.raises(ShippingError):
            restored.catalog.save('prices',{f:v[f] for f in PRICE_FIELDS},identifier=v['id'],revision=1,state='ready',expected=(1,1))


def test_schema_detects_bad_normalized_price(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c=customer(s);p=product(s);v=price(s,c,p)
        s.connection.execute("UPDATE catalog_prices SET amount_decimal='999' WHERE id=?",(v['id'],))
        with pytest.raises(ShippingError):validate_schema(s.connection,required=True)


def test_outer_transaction_rolls_back_all_edits(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        with pytest.raises(ShippingError):
            with s._transaction():
                product(s);raise ShippingError('합성 실패')
        assert s.catalog.list('products')==[] and s.connection.execute('SELECT count(*) FROM catalog_events').fetchone()[0]==0


def test_closed_store_gives_safe_error_and_unchanged_loading_time(tmp_path):
    s=ShippingStore(tmp_path/'s.db');p=product(s)
    before=s.connection.execute('SELECT confirmed_at FROM catalog_loading').fetchone()[0]
    values={f:p[f] for f in PRODUCT_FIELDS};values['memo']='메모만 수정'
    s.catalog.save('products',values,identifier=p['id'],revision=1,state='ready')
    assert s.connection.execute('SELECT confirmed_at FROM catalog_loading').fetchone()[0]==before
    s.close()
    with pytest.raises(ShippingError,match='닫혀'):s.catalog.save('products',values)
    with pytest.raises(ShippingError,match='닫혀'):s.catalog.set_active('products',p['id'],2,False)


def test_price_basis_excludes_private_notes_and_ignores_unrelated_edits(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c=customer(s);p=product(s,box_units='1,000',memo='제품 비고 원문',formtec='로컬 라벨 파일')
        v=price(s,c,p);basis=json.loads(v['basis_json'])
        assert set(basis['customer'])=={'id','revision','name','business_number'}
        assert set(basis['product'])=={'id','revision','name','spec','box_units','unit'}
        cv={f:c[f] for f in MASTER_FIELDS['customers']};cv.update(memo='거래처 메모 변경',phone='010-0000-0000')
        s.references.save('customers',cv,identifier=c['id'],revision=1,state='ready')
        pv={f:p[f] for f in PRODUCT_FIELDS};pv.update(memo='비고만 변경',formtec='다른 라벨',loading='80',box_units='1000.0')
        current=s.catalog.save('products',pv,identifier=p['id'],revision=1,state='ready')
        assert s.catalog.issues(v)==[]
        pv['box_units']='500';s.catalog.save('products',pv,identifier=p['id'],revision=current['revision'],state='ready')
        assert s.catalog.issues(v)==['제품 정보 변경 · 재확인 필요']
