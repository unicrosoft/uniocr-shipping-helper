from copy import deepcopy
from io import BytesIO
import hashlib
import json
import sqlite3
from pathlib import Path
import pytest
from PIL import Image
from uni_data.shipping_store import ShippingStore, Shipment, Item, ShippingError
from uni_data import proof_storage as files, proof_review as review, delivery_storage
from uni_data.proof_files import ProofFile
from uni_data.proof_comparison import compare, MATCH, DIFFERENT, CHECK


def raw(*lines, confidence=.99):
    return {'engine':'existing local engine','offline':True,'pages':[{'index':0,'width':900,'height':1200,
        'words':[{'text':line,'line':i,'order':i,'polygon':[[10,10+i*30],[800,10+i*30],[800,30+i*30],[10,30+i*30]],'confidence':confidence} for i,line in enumerate(lines)]}]}


def file(color='white'):
    stream=BytesIO();Image.new('RGB',(100,100),color).save(stream,format='PNG');data=stream.getvalue()
    return ProofFile('합성증빙.png','image/png',data,hashlib.sha256(data).hexdigest())


@pytest.fixture
def context(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.db')
    record=store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',unloading_place='합성 수령처',unloading_date='2026-11-10',
                               items=[Item('합성 컵','12','박스','6.5온스')]))
    identifier=files.add(store,record,'delivery_receipt',[file()])[0]
    yield store,record,identifier
    store.close()


def finished(context, value=None):
    store,record,identifier=context;run=review.start(store,record,identifier)
    value=value or raw('거래처: 합성 거래처','품목명: 합성 컵 | 규격: 6.5온스 | 수량: 12 | 단위: 박스')
    review.finish(store,record.id,identifier,run,raw=value)
    return review.read(store,record.id,identifier)


def approve(context, data):
    store,record,identifier=context
    return review.confirm(store,store.get(record.id),identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])


@pytest.mark.parametrize('line,state',[
    ('품목명: 합성 컵 | 수량: 12',MATCH),
    ('품목명: 합성 컵 | 수량: 13',DIFFERENT),
    ('품목명: 다른 합성 품목 | 수량: 12',DIFFERENT),
    ('품목명: 합성 컵 | 수량: 1O',CHECK),
    ('품목명: 합성 컵 | 수량: 12+3',CHECK),
])
def test_labelled_comparison_only_with_explicit_evidence(context,line,state):
    store,record,identifier=context
    value=raw('거래처: 합성 거래처',line)
    assert compare(record,value['pages'],kind='statement')['state']==state
    assert store.get(record.id)==record


@pytest.mark.parametrize('company,state',[('합성 거래처',MATCH),('다른 합성 업체',DIFFERENT)])
def test_customer_match_and_difference(context,company,state):
    _,record,_=context
    result=compare(record,raw('거래처: '+company,'품목명: 합성 컵 | 수량: 12')['pages'],kind='delivery_receipt')
    assert result['state']==state


def test_recipient_role_does_not_become_customer(context):
    _,record,_=context
    result=compare(record,raw('수령처: 합성 수령처','품목명: 합성 컵 | 수량: 12')['pages'],kind='delivery_receipt')
    assert result['state']==MATCH and result['fields'][0]['expected']==record.unloading_place


@pytest.mark.parametrize('date_text',['2026-11-10','2026-11-11','11/10','일자 미확인'])
def test_document_date_never_becomes_an_error_or_inferred_year(context,date_text):
    _,record,_=context
    result=compare(record,raw('납품일: '+date_text)['pages'],kind='statement')
    assert result['state']==CHECK and result['fields'][0]['actual']==date_text


def test_low_confidence_unknown_values_and_duplicate_names_stay_uncertain(context):
    _,record,_=context
    result=compare(record,raw('거래처: 다른 합성 업체',confidence=.4)['pages'],kind='statement')
    assert result['state']==CHECK
    result=compare(record,raw('거래처: 다른 합성 업체',confidence=.82)['pages'],kind='statement')
    assert result['fields'][0]['state']==CHECK  # Same advisory boundary as existing UniOCR.
    record.items.append(deepcopy(record.items[0]))
    result=compare(record,raw('품목명: 합성 컵 | 수량: 14')['pages'],kind='statement')
    assert result['state']==CHECK


def test_pallet_extraction_without_an_actual_pallet_quantity_is_manual(context):
    _,record,_=context
    result=compare(record,raw('파레트 종류: 합성 | 파레트 규격: 1100 | 파레트 수량: 3')['pages'],kind='pallet_slip')
    assert result['state']==CHECK and len(result['fields'])==3


def test_ocr_originals_user_confirmation_and_reopen_never_complete_a_task(context):
    store,record,identifier=context
    data=finished(context);assert data['comparison']['state']==MATCH
    assert not data['verified_at'] and review.summaries(store)[record.id]['warning']
    at=approve(context,data);assert at
    assert not review.summaries(store)[record.id]['warning']
    assert all(task.state=='pending' for task in store.get(record.id).tasks)
    path=store.path;store.close();store.__init__(path)
    saved=review.read(store,record.id,identifier)
    assert saved['raw']==data['raw'] and saved['verified_at']==at
    assert review.original(store,record.id,identifier).data==file().data
    assert saved['events'][0]['action']=='OCR 대조 후 사용자 확인'


def test_expected_data_change_invalidates_review_but_memo_and_task_changes_do_not(context):
    store,record,identifier=context
    data=finished(context);approve(context,data)
    current=store.get(record.id);current.memo='합성 메모';store.save(current)
    assert review.read(store,record.id,identifier)['verified_at']
    current=store.get(record.id);current.items[0].quantity='20';store.save(current)
    changed=review.read(store,record.id,identifier)
    assert changed['state']=='stale' and not changed['verified_at'] and len(changed['events'])==1
    assert changed['comparison']['state']==DIFFERENT
    with pytest.raises(ShippingError):approve(context,data)


def test_failure_cancel_retry_and_late_result_keep_the_original(context):
    store,record,identifier=context
    run=review.start(store,record,identifier)
    with pytest.raises(ShippingError):review.finish(store,record.id,identifier,run,raw={'bad':1})
    review.finish(store,record.id,identifier,run,state='failed')
    assert review.read(store,record.id,identifier)['state']=='failed'
    retry=review.start(store,record,identifier)
    newer=review.start(store,record,identifier,restart=True)
    with pytest.raises(ShippingError):review.finish(store,record.id,identifier,retry,raw=raw('合成'))
    review.finish(store,record.id,identifier,newer,state='cancelled')
    assert review.original(store,record.id,identifier).data==file().data
    assert review.read(store,record.id,identifier)['state']=='cancelled'


def test_unreadable_ocr_can_be_explicitly_checked_from_original(context):
    store,record,identifier=context
    data=review.read(store,record.id,identifier);approve(context,data)
    assert review.read(store,record.id,identifier)['events'][0]['action']=='원본 직접 확인'


def test_shipping_completed_still_warns_after_delivery_until_evidence_is_resolved(context):
    store,record,identifier=context
    approve(context,finished(context))
    assert not review.summaries(store)[record.id]['warning']
    delivery_storage.set_completed(store,record,True,0)
    assert '파레트 출고 여부 확인 필요' in review.summaries(store)[record.id]['reasons']
    files.set_pallet(store,record,'no',0)
    approve(context,review.read(store,record.id,identifier))
    current=store.get(record.id);current.status='completed';store.save(current)
    assert not review.summaries(store)[record.id]['warning']
    files.trash(store,store.get(record.id),identifier,1)
    assert review.summaries(store)[record.id]['warning']


def test_before_delivery_no_missing_warning_and_no_pallet_slip_required_when_none(context):
    store,record,identifier=context
    files.trash(store,record,identifier,1)
    assert review.summaries(store)[record.id]['caption']=='증빙 대기'
    files.set_pallet(store,record,'no',0)
    delivery_storage.set_completed(store,record,True,0)
    assert review.summaries(store)[record.id]['reasons']==['인수증·영수증·거래명세서 미첨부']


def test_pallet_slip_missing_and_cancelled_trash_exclusions(context):
    store,record,identifier=context
    approve(context,finished(context));files.set_pallet(store,record,'yes',0)
    delivery_storage.set_completed(store,record,True,0)
    assert '파레트 전표 미첨부' in review.summaries(store)[record.id]['reasons']
    current=store.get(record.id);current.status='cancelled';current.cancel_reason='합성 취소';store.save(current)
    assert record.id not in review.summaries(store)


def test_deleted_restored_proof_requires_review_and_preserves_runs(context):
    store,record,identifier=context;approve(context,finished(context))
    files.trash(store,record,identifier,1)
    files.trash(store,record,identifier,2,restore=True)
    data=review.read(store,record.id,identifier)
    assert not data['verified_at'] and data['raw'] and len(data['events'])==1


def test_multiple_pages_and_files_count_one_shipment(context):
    store,record,identifier=context
    value=raw('거래처: 합성 거래처');page=deepcopy(value['pages'][0]);page['index']=1;value['pages'].append(page)
    finished(context,value)
    other=file();other=ProofFile('합성2.png',other.media_type,other.data,other.sha256)
    files.add(store,record,'statement',[other])
    assert len(review.summaries(store))==1
    assert len(review.read(store,record.id,identifier)['raw']['pages'])==2


def test_metadata_filter_and_count_agree_with_summaries_even_with_na_tasks(context):
    from uni_data.shipping_query import fetch,Inquiry
    store,record,identifier=context
    files.trash(store,record,identifier,1)
    current=store.get(record.id)
    for task in current.tasks:
        if task.title=='영수증 처리':task.state='na';task.excluded=True
    current=store.save(current)
    delivery_storage.set_completed(store,current,True,0)
    assert review.warning_count(store)==1
    result=fetch(store,Inquiry(proof_only=True))
    assert result['count']==1 and result['rows'][0]['id']==record.id
    assert review.summaries(store)[record.id]['warning']


def test_finished_comparison_rechecks_on_edit_and_receipt_ignores_pallet_edits(context):
    store,record,identifier=context
    data=finished(context);at=approve(context,data)
    files.set_pallet(store,record,'no',0)
    assert review.read(store,record.id,identifier)['verified_at']==at
    review.start(store,record,identifier);run=review.statuses(store,record.id)[identifier]['run_id']
    review.finish(store,record.id,identifier,run,raw=raw('거래처: 다른 업체'))
    assert '불일치' in ' '.join(review.summaries(store)[record.id]['reasons'])
    changed=store.get(record.id);changed.customer='다른 업체';store.save(changed)
    assert review.read(store,record.id,identifier)['state']=='stale'
    assert '불일치' not in ' '.join(review.summaries(store)[record.id]['reasons'])


def test_schema6_copy_backup_migration_preserves_all_old_tables(tmp_path):
    path=tmp_path/'synthetic-v6.db';store=ShippingStore(path,upgrade=True)
    record=store.save(Shipment(customer='합성 이전 자료',shipping_company='jiwoo'))
    identifier=files.add(store,record,'statement',[file()])[0]
    with store.connection:
        for table in ('proof_review_events','proof_review_heads','proof_ocr_runs','proof_review_meta'):
            store.connection.execute('DROP TABLE '+table)
        from conftest import remove_reference_extension
        remove_reference_extension(store.connection)
        store.connection.execute('PRAGMA user_version=6')
    tables=[r[0] for r in store.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    before={t:[tuple(r) for r in store.connection.execute('SELECT rowid,* FROM '+t)] for t in tables}
    store.close()
    store=ShippingStore(path,upgrade=True)
    try:
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==13
        assert store.migration_backup
        with sqlite3.connect(store.migration_backup) as backup:
            assert backup.execute('PRAGMA user_version').fetchone()[0]==6
            assert before=={t:[tuple(r) for r in backup.execute('SELECT rowid,* FROM '+t)] for t in tables}
        assert before=={t:[tuple(r) for r in store.connection.execute('SELECT rowid,* FROM '+t)] for t in tables}
        assert review.read(store,record.id,identifier)['state']=='pending'
    finally:store.close()


def test_migration_rolls_back_on_failure_and_keeps_backup(tmp_path,monkeypatch):
    import uni_data.shipping_store as module
    path=tmp_path/'synthetic-v6.db';store=ShippingStore(path,upgrade=True)
    with store.connection:
        for table in ('proof_review_events','proof_review_heads','proof_ocr_runs','proof_review_meta'):store.connection.execute('DROP TABLE '+table)
        from conftest import remove_reference_extension
        remove_reference_extension(store.connection)
        store.connection.execute('PRAGMA user_version=6')
    store.close()
    def fail(c):
        c.execute('CREATE TABLE should_rollback(value TEXT)')
        raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(module,'_upgrade_review_tables',fail)
    with pytest.raises(ShippingError):ShippingStore(path,upgrade=True)
    c=sqlite3.connect(path)
    try:
        assert c.execute('PRAGMA user_version').fetchone()[0]==6
        assert c.execute("SELECT name FROM sqlite_master WHERE name='should_rollback'").fetchone() is None
    finally:c.close()
    assert len(list(tmp_path.glob('before-review-v7-*.sqlite3')))==1


def test_detected_table_headers_link_each_quantity_without_fixed_coordinates(context):
    _,record,_=context
    values=[]
    for line,contents in enumerate([[(50,'품목명'),(400,'규격'),(700,'수량(BOX)')],
                                    [(50,'합성 컵'),(400,'6.5온스'),(700,'12')]]):
        for order,(x,text) in enumerate(contents):
            values.append({'text':text,'line':line,'order':order,'confidence':.99,
                'polygon':[[x,20+line*40],[x+70,20+line*40],[x+70,45+line*40],[x,45+line*40]]})
    page={'index':0,'width':900,'height':200,'words':values}
    result=compare(record,[page],kind='statement')
    quantity=next(x for x in result['fields'] if x['field']=='수량')
    assert quantity['state']==MATCH and quantity['actual']=='12'
    assert next(x for x in result['fields'] if x['field']=='단위')['actual']=='박스'
    assert '거래처명 또는 수령처' in result['missing']


def test_history_can_read_prior_ocr_without_confirming_it_as_current(context):
    store,record,identifier=context
    first=finished(context);approve(context,first)
    second=finished(context,raw('거래처: 바뀐 합성 업체'))
    prior=review.read(store,record.id,identifier,run_id=first['run_id'])
    assert prior['historical'] and prior['raw']==first['raw'] and len(prior['runs'])==2
    with pytest.raises(ShippingError):approve(context,prior)
    assert review.read(store,record.id,identifier)['run_id']==second['run_id']


def test_standalone_public_database_api_exposes_review_without_connection(context):
    from uni_data import Database
    store,record,identifier=context
    with Database(store.path) as api:
        run=api.begin_proof_ocr(record,identifier)
        api.finish_proof_ocr(record.id,identifier,run,raw=raw('거래처: 합성 거래처'))
        data=api.proof_review(record.id,identifier)
        assert data['raw'] and api.proof_warnings()[record.id]['warning']
        api.confirm_proof_review(record,identifier,expected=data['expected_key'],run=run,revision=data['file_revision'])
        assert not api.proof_warnings()[record.id]['warning']


def test_backup_restore_preserves_raw_review_events_original_and_warning(context,tmp_path):
    store,record,identifier=context
    data=finished(context);at=approve(context,data)
    backup=tmp_path/'synthetic-review-backup.db';store.backup(backup)
    record=store.get(record.id);record.customer='변경된 합성 거래처';store.save(record)
    assert review.read(store,record.id,identifier)['state']=='stale'
    store.restore(backup)
    restored=review.read(store,record.id,identifier)
    assert restored['raw']==data['raw'] and restored['verified_at']==at
    assert restored['events'][0]['action']=='OCR 대조 후 사용자 확인'
    assert review.original(store,record.id,identifier).data==file().data
    assert not review.summaries(store)[record.id]['warning']


def test_replacement_requires_review_but_keeps_completed_tasks_and_old_raw(context):
    store,record,identifier=context
    data=finished(context);approve(context,data)
    record.tasks[3].state='done';record=store.save(record);completed_at=record.tasks[3].completed_at
    replacement=files.add(store,record,'delivery_receipt',[file('gray')])[0]
    old=next(r for r in files.listing(store,record.id) if r['id']==identifier)
    files.trash(store,record,identifier,old['revision'])
    assert store.get(record.id).tasks[3].completed_at==completed_at
    assert review.read(store,record.id,identifier)['raw']==data['raw']
    assert review.read(store,record.id,replacement)['state']=='pending'
    assert review.summaries(store)[record.id]['warning']
