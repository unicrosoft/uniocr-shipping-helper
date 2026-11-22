"""Standalone selected-date-missing projection; no Qt/application imports."""
from contextlib import closing
from uni_data.shipping_store import ShippingStore,Shipment
from uni_data.shipping_query import Inquiry,identifiers,undated_identifiers
from uni_data.shipping_trash import set_state


def test_missing_selected_date_preserves_company_method_status_and_trash(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        missing=s.save(Shipment(customer='합성 날짜 미정',shipping_company='jiwoo',dispatch_method='gosok'))
        dated=s.save(Shipment(customer='합성 날짜 지정',shipping_company='jiwoo',dispatch_method='gosok',loading_date='2026-11-15'))
        other=s.save(Shipment(customer='합성 다른 수단',shipping_company='jiwoo',dispatch_method='jl'))
        hidden=s.save(Shipment(customer='합성 휴지통',shipping_company='jiwoo',dispatch_method='gosok'))
        set_state(s,hidden.id,hidden.version,True);before=s.connection.serialize()
        spec=Inquiry(company='jiwoo',method='gosok',date_basis='loading',start='2026-11-01',end='2026-11-30')
        assert identifiers(s,spec)==(dated.id,)
        assert undated_identifiers(s,spec)==(missing.id,)
        assert s.connection.serialize()==before


def test_missing_projection_borrows_caller_transaction(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        r=s.save(Shipment(customer='합성 날짜',shipping_company='jiwoo'));before=s.connection.serialize()
        s.connection.execute('BEGIN IMMEDIATE');s.connection.execute('UPDATE shipments SET memo=? WHERE id=?',('저장 전 입력',r.id))
        assert undated_identifiers(s,Inquiry(date_basis='loading'))==(r.id,)
        assert s.connection.in_transaction and s.get(r.id).memo=='저장 전 입력'
        s.connection.rollback();assert s.connection.serialize()==before
