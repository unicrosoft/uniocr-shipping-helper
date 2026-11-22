from dataclasses import asdict,replace
from threading import Event
import hashlib,json,sqlite3
import pytest
from closing_data import ReportSpec,opened,collect,details,total,Cancelled
from closing_preview import document,detail_body
from shipping_store import ShippingError,Shipment,SCHEMA_VERSION


def spec(kind='pallet',**kwargs):
    return ReportSpec(kind=kind,start='2026-11-01',end='2026-11-30',**kwargs)


def fingerprint(store):return hashlib.sha256(store.connection.serialize()).hexdigest()


def test_read_only_snapshot_candidates_and_attachments_do_not_change_any_data(seeded):
    store,v=seeded;before=fingerprint(store)
    with opened(store.path) as reader:
        def deny_original(action,table,column,*_):
            if action==sqlite3.SQLITE_READ and (column in ('original','image','original_words_json')):return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        reader.connection.set_authorizer(deny_original)
        result=collect(reader,spec());assert len(result['rows'])==6
        a=next(r for r in result['rows'] if r['id']==v['a'].id)
        assert a['complete'] and not a['proof_status']['warning'] and a['slip_task']=='완료'
        data=details(reader,a,spec())
        quantity=[f['actual'] for d in data['files'] for f in d['candidates'] if f['field']=='파레트 수량']
        assert quantity==['1O'] and data['files'][0]['state']=='confirmed'
        assert '파레트 수량 합계 미산출' in total(result)
        html=document(result,{r['id']:details(reader,r,spec()) for r in result['rows']})
        assert '[OCR 후보]' in html and '1O' in html and '회사 양식' in html and '합산 안 함' in html
        with pytest.raises(sqlite3.OperationalError):reader.connection.execute("UPDATE shipments SET customer='not permitted'")
    assert fingerprint(store)==before and store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION


@pytest.mark.parametrize('kind,expected', [('gosok',150000),('jl',180000)])
def test_fares_keep_missing_and_reference_values_separate(seeded,kind,expected):
    store,v=seeded;before=fingerprint(store)
    with opened(store.path) as reader:
        snapshot=collect(reader,spec(kind));rows=snapshot['rows']
        assert sum(r['fare'] for r in rows if r['fare'] is not None)==expected
        assert all(r['dispatch_method']==kind for r in rows)
        if kind=='gosok':
            assert len(rows)==2 and sum(r['fare'] is None for r in rows)==1
            missing=next(r for r in rows if r['fare'] is None)
            assert '미확인' in detail_body(missing,details(reader,missing,spec(kind)),spec(kind))
        else:
            row=rows[0];data=details(reader,row,spec(kind));body=detail_body(row,data,spec(kind))
            assert '120000' in body and '130000' in body and '999,999' in body
            assert row['warnings'] and '출고 조건 변경' in ' '.join(row['warnings'])
        html=document(snapshot,{})
        assert f'{expected:,}원' in html and '청구·지급 합계 아님' in html
    assert fingerprint(store)==before


def test_no_100_or_200_row_truncation_and_all_rows_appear_in_preview(seeded):
    store,v=seeded
    for i in range(251):store.save(Shipment(customer=f'합성 대량 {i:03}',shipping_company='hyundai',loading_date='2026-11-16'))
    with opened(store.path) as reader:
        snapshot=collect(reader,spec(company='hyundai'));assert len(snapshot['rows'])==251
        assert len({r['id'] for r in snapshot['rows']})==251
        html=document(snapshot,{r['id']:details(reader,r,spec(company='hyundai')) for r in snapshot['rows']})
        assert all(f'합성 대량 {i:03}' in html for i in range(251))


@pytest.mark.parametrize('kind,basis',[('bad','loading'),('pallet','confirmed'),('jl','bad')])
def test_invalid_report_choices_fail_before_read(kind,basis):
    with pytest.raises(ShippingError):spec(kind,basis=basis).inquiry()


@pytest.mark.parametrize('start,end',[('','2026-11-01'),('2026-11-30','2026-11-01'),('2026-02-30','2026-11-30')])
def test_invalid_dates_are_not_replaced_by_today(start,end):
    with pytest.raises(ShippingError):ReportSpec(start=start,end=end).inquiry()


def test_existing_query_company_date_holds_cancelled_and_trash_rules(seeded):
    store,v=seeded
    missing=store.save(Shipment(customer='합성 미정',shipping_company='hyundai'))
    cancelled=store.save(Shipment(customer='합성 취소',shipping_company='hyundai',loading_date='2026-11-14',status='cancelled',cancel_reason='합성 사유'))
    from uni_data.shipping_trash import set_state
    hidden=store.save(Shipment(customer='합성 휴지통',shipping_company='hyundai',loading_date='2026-11-14'))
    set_state(store,hidden.id,hidden.version,True)
    with opened(store.path) as reader:
        result=collect(reader,spec(company='hyundai'))
        assert [r['id'] for r in result['rows']]==[cancelled.id]
        assert missing.id not in {r['id'] for r in result['rows']}
        confirmed=ReportSpec('gosok','confirmed','2026-11-10','2026-11-30')
        assert collect(reader,confirmed)['rows']==[]  # Explicit Nov 9 confirmation is not its Nov 12 loading day.


def test_changed_and_deleted_proof_results_are_not_silently_reused(seeded):
    store,v=seeded
    with opened(store.path) as reader:
        result=collect(reader,spec());old=next(r for r in result['rows'] if r['id']==v['a'].id)
    changed=store.get(v['a'].id);changed.items[0].quantity='5';store.save(changed)
    with opened(store.path) as reader:
        with pytest.raises(ShippingError,match='바뀌'):details(reader,old,spec())
        result=collect(reader,spec());new=next(r for r in result['rows'] if r['id']==old['id'])
        data=details(reader,new,spec());assert data['files'][0]['state']=='stale'
        assert new['slip_task']=='완료' and not new['complete']


def test_corrupt_confirmed_fare_is_not_replaced_by_reference(seeded):
    store,v=seeded
    store.connection.execute('UPDATE jl_confirmations SET confirmed_fare_won=1 WHERE shipment_id=?',(v['j'].id,));store.connection.commit()
    with opened(store.path) as reader:
        result=collect(reader,spec('jl'))
        assert result['rows'][0]['fare'] is None and result['rows'][0]['warnings']
        assert '단순 합계 미산출' in total(result) and '0원' not in total(result)


def test_cancel_and_unsupported_schema_never_migrate_or_create(tmp_path,seeded):
    store,v=seeded;before=fingerprint(store);stop=Event();stop.set()
    with pytest.raises(Cancelled):
        with opened(store.path,stop):pass
    assert fingerprint(store)==before
    with pytest.raises(ShippingError):
        with opened(tmp_path/'missing.sqlite3'):pass
    assert not (tmp_path/'missing.sqlite3').exists()
    store.connection.execute('PRAGMA user_version=99');store.connection.commit();before=fingerprint(store)
    with pytest.raises(ShippingError):
        with opened(store.path):pass
    assert fingerprint(store)==before


def test_html_is_literal_and_cannot_link_or_load_user_content(seeded):
    store,v=seeded
    r=store.get(v['g'].id);r.customer='<img src="https://invalid.test/private" onerror="bad()">';store.save(r)
    with opened(store.path) as reader:
        snapshot=collect(reader,spec('gosok'));html=document(snapshot,{})
        assert '&lt;img' in html and '<img' not in html and '<script' not in html


def test_unconfirmed_other_date_is_labelled_and_selected_date_is_not_invented(seeded):
    from hashlib import sha256
    from request_document import RequestPacket,SourceEvidence,PageEvidence
    from request_storage import RegistrationEvidence
    from uni_data.proof_storage import load
    store,v=seeded;file=load(store,v['a'].id,v['slip']);image=file.data
    packet=RequestPacket((SourceEvidence('a'*32,'synthetic.png','image/png',image,sha256(image).hexdigest(),
        (PageEvidence(0,24,24,0,image,(),()),)),),{'engine':'synthetic','offline':True})
    record=Shipment(customer='합성 날짜 미확인',shipping_company='jiwoo',loading_date='2026-11-16',unloading_date='2026-11-16')
    trace=dict(kind='needs_review',reason='invalid_or_conflicting',value=record.unloading_date,
        reference_date='2026-11-15',raw_values=['서로 다른 날짜'],interpreted_values=[record.unloading_date],origins=[],year_evidence=[])
    r=store.register_request(record,RegistrationEvidence(packet,{'proposed':asdict(record),'date_provenance':{'unloading_date':trace}}))
    with opened(store.path) as reader:
        loading=collect(reader,spec());row=next(x for x in loading['rows'] if x['id']==r.id)
        from closing_preview import cells
        assert '날짜 확인 필요' in cells(row,spec())[1]
        assert r.id not in {x['id'] for x in collect(reader,spec(basis='unloading'))['rows']}


def test_explicit_zero_is_preserved_and_current_method_change_is_flagged(seeded):
    from uni_data import jl_storage
    store,v=seeded;value,revision=jl_storage.read(store,v['g'].id,confirmation=True)
    value.confirmed_fare='0';jl_storage.save_confirmation(store,v['g'],value,revision)
    changed=store.get(v['j'].id);changed.dispatch_method='gosok';store.save(changed)
    with opened(store.path) as reader:
        result=collect(reader,spec('gosok'));by={r['id']:r for r in result['rows']}
        assert by[v['g'].id]['fare']==0 and by[v['missing'].id]['fare'] is None
        assert by[v['j'].id]['fare']==180000 and '배차 수단' in ' '.join(by[v['j'].id]['warnings'])
