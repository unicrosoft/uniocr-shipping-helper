"""Synthetic shipping records only. Never touch the production data directory."""
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import pytest

from shipping_store import (ShippingStore, Shipment, Task, Item, ShippingError,
                            DEFAULT_TASKS, APPLICATION_ID, SCHEMA_VERSION, default_database_path)


@pytest.fixture
def store(tmp_path):
    result = ShippingStore(tmp_path / 'synthetic.sqlite3')
    yield result
    result.close()


def sample(**kwargs):
    return Shipment(customer='가상 거래처', request_date='2026-10-27',
                    items=[Item('합성 품목 A', '2박스+낱개3', '상자'), Item('합성 품목 B', '1.5', 'kg')], **kwargs)


def test_create_and_restart_preserves_full_record(store):
    record = store.save(synthetic_company(sample(urgent=True, memo='가상 연락 내용', loading_date='2026-10-28',
                              loading_time='09:30', transport='own', driver='가상 기사')))
    assert record.version == 1 and record.created_at and record.memo_created_at == record.memo_updated_at
    assert [t.title for t in record.tasks] == list(DEFAULT_TASKS)
    assert len(store.list(on_date='2026-10-27')) == len(store.list(on_date='2026-10-28')) == 1
    store.close()
    reopened = ShippingStore(store.path)
    try:
        assert asdict(reopened.get(record.id)) == asdict(record)
        assert reopened.get(record.id).items[0].quantity == '2박스+낱개3'
        assert len(reopened.history(record.id)) == 1
    finally:
        reopened.close()


def test_day_deduplicates_items_pages_and_all_three_dates(store):
    saved = store.save(synthetic_company(sample(loading_date='2026-10-27', unloading_date='2026-10-27')))
    assert len(store.list(on_date='2026-10-27')) == 1
    assert len(store.get(saved.id).items) == 2
    assert store.list(on_date='2026-10-28') == []
    undated = store.save(synthetic_company(Shipment(customer='미정 건')))
    assert [r['id'] for r in store.list(undated=True)] == [undated.id]
    assert len(store.list()) == 2


def test_independent_tasks_timestamp_na_exclusion_and_restoration(store):
    record = store.save(synthetic_company(sample()))
    synthetic_proofs(store,record)
    record.tasks[-1].state = 'done'  # Closing slip may precede request sharing.
    record = store.save(synthetic_company(record))
    when = record.tasks[-1].completed_at
    assert when and record.tasks[0].state == 'pending' and record.status == 'active'
    record.tasks[-1].title = '전표 마감 수정'
    record.tasks[1].state = 'na'
    record.tasks[2].excluded = True
    record.tasks.append(Task('기사에게 직접 연락', state='done'))
    record = store.save(synthetic_company(record))
    assert record.tasks[-2].completed_at == when
    assert record.tasks[1].completed_at == ''
    assert store.list()[0]['pending_count'] == 2
    record.tasks[2].excluded = False
    record.tasks[-2].state = 'pending'
    record = store.save(synthetic_company(record))
    assert record.tasks[-2].completed_at == ''
    assert len(store.history(record.id)) == 4
    history = '\n'.join(r['before_json'] for r in store.history(record.id))
    assert when in history and '기사에게 직접 연락' in history


def test_schedule_urgent_cancel_reopen_keep_history_and_memo_times(store):
    record = store.save(synthetic_company(sample(memo='원래 메모', loading_date='2026-10-28')))
    memo_at = record.memo_updated_at
    record.loading_date = '2026-10-30'
    record.urgent = True
    record = store.save(synthetic_company(record))
    assert record.memo_updated_at == memo_at
    before = json.loads(store.history(record.id)[0]['before_json'])
    after = json.loads(store.history(record.id)[0]['after_json'])
    assert before['loading_date'] == '2026-10-28' and after['loading_date'] == '2026-10-30'
    assert before['urgent'] is False and after['urgent'] is True
    record.status, record.cancel_reason = 'cancelled', '가상 요청 취소'
    record = store.save(synthetic_company(record))
    cancelled_at = record.cancelled_at
    assert cancelled_at and len(store.list(status='cancelled')) == 1
    record.status, record.memo = 'active', '수정 메모'
    record = store.save(synthetic_company(record))
    assert record.memo_created_at == memo_at and record.memo_updated_at != memo_at
    assert record.cancelled_at == cancelled_at
    assert any(json.loads(r['after_json'])['status'] == 'cancelled' for r in store.history(record.id))


@pytest.mark.parametrize('query', ['가상', '품목 B', '기사', '시흥', '울산', '2026-10-28', '메모', '진행 중', '자차'])
def test_parameterized_search_all_requested_fields(store, query):
    saved = store.save(synthetic_company(sample(driver='가상 기사', loading_place='시흥', unloading_place='울산',
        loading_date='2026-10-28', memo='합성 메모', transport='own')))
    assert [r['id'] for r in store.list(query=query)] == [saved.id]


def test_search_quotes_wildcards_unicode_and_sorting(store):
    normal = store.save(synthetic_company(sample()))
    cancelled = store.save(synthetic_company(sample(status='cancelled', cancel_reason='취소')))
    urgent = store.save(synthetic_company(sample(urgent=True)))
    complete = store.save(synthetic_company(sample(status='completed')))
    assert [r['id'] for r in store.list()] == [urgent.id, normal.id, complete.id, cancelled.id]
    assert not store.list(query="' OR 1=1 --")
    assert not store.list(query='%') and not store.list(query='_')
    value = store.save(synthetic_company(Shipment(customer='ABC_100%\\한글')))
    for query in ('abc', '_100%', '\\한글'):
        assert [r['id'] for r in store.list(query=query)] == [value.id]


@pytest.mark.parametrize('change', [
    {'customer': ''}, {'status': 'deleted'}, {'transport': 'auto'}, {'loading_date':'2026-02-30'},
    {'loading_date':'2026-1-1'}, {'loading_time':'10:00'},
    {'loading_date':'2026-10-28','loading_time':'99:00'}, {'status':'cancelled','cancel_reason':''},
])
def test_validation_failure_preserves_saved_record(store, change):
    saved = store.save(synthetic_company(sample()))
    record = deepcopy(saved)
    for name, value in change.items(): setattr(record, name, value)
    with pytest.raises(ShippingError): store.save(synthetic_company(record))
    assert asdict(store.get(saved.id)) == asdict(saved)
    assert len(store.history(saved.id)) == 1


def test_conflicting_editor_cannot_overwrite_newer_task_update(store):
    first = store.save(synthetic_company(sample()))
    second = deepcopy(first)
    second.tasks[0].state = 'done'
    latest = store.save(synthetic_company(second))
    first.memo = '오래된 입력'
    with pytest.raises(ShippingError, match='다른 작업'): store.save(synthetic_company(first))
    assert asdict(store.get(first.id)) == asdict(latest)


def test_transaction_failure_rolls_back_parent_children_and_history(store):
    saved = store.save(synthetic_company(sample()))
    store.connection.execute("CREATE TRIGGER synthetic_failure BEFORE INSERT ON tasks BEGIN SELECT RAISE(ABORT,'fixture'); END")
    changed = deepcopy(saved)
    changed.memo = '저장 실패 시험'
    changed.items.append(Item('추가 품목', '3', '개'))
    with pytest.raises(ShippingError, match='저장하지 못했습니다'): store.save(synthetic_company(changed))
    assert asdict(store.get(saved.id)) == asdict(saved)
    assert len(store.history(saved.id)) == 1 and changed.version == saved.version


def test_busy_database_fails_without_mutating_previous_contents(store):
    saved = store.save(synthetic_company(sample()))
    connection = sqlite3.connect(store.path)
    connection.execute('BEGIN IMMEDIATE')
    store.connection.execute('PRAGMA busy_timeout=10')
    saved.memo = '경합 테스트'
    try:
        with pytest.raises(ShippingError): store.save(synthetic_company(saved))
    finally:
        connection.rollback()
        connection.close()
    assert store.get(saved.id).memo == ''


def test_backup_restore_and_pre_restore_recovery_keep_full_history(store, tmp_path):
    original = store.save(synthetic_company(sample(memo='백업 시점')))
    backup = store.backup(tmp_path / 'backup.sqlite3')
    original.memo = '복원 전 새 내용'
    newer = store.save(synthetic_company(original))
    recovery = store.restore(backup)
    assert store.get(original.id).memo == '백업 시점'
    assert len(store.history(original.id)) == 1
    recovery_store = ShippingStore(recovery)
    try:
        assert asdict(recovery_store.get(original.id)) == asdict(newer)
        assert len(recovery_store.history(original.id)) == 2
    finally: recovery_store.close()
    assert backup.is_file() and not list(tmp_path.glob('*.partial'))


@pytest.mark.parametrize('kind', ['garbage', 'foreign', 'future', 'incomplete'])
def test_invalid_restore_and_open_never_overwrite_or_initialize(store, tmp_path, kind):
    saved = store.save(synthetic_company(sample()))
    incoming = tmp_path / 'invalid.sqlite3'
    if kind == 'garbage': incoming.write_bytes(b'not a database')
    else:
        connection = sqlite3.connect(incoming)
        connection.execute('CREATE TABLE unrelated (value TEXT)')
        if kind in ('future','incomplete'):
            connection.execute(f'PRAGMA application_id={APPLICATION_ID}')
            connection.execute('PRAGMA user_version=' + (str(SCHEMA_VERSION+1) if kind == 'future' else '1'))
        connection.close()
    before = incoming.read_bytes()
    with pytest.raises(ShippingError): store.restore(incoming)
    with pytest.raises(ShippingError): ShippingStore(incoming)
    assert incoming.read_bytes() == before
    assert asdict(store.get(saved.id)) == asdict(saved)


def test_backup_never_overwrites_existing_file(store, tmp_path):
    target = tmp_path / 'existing.sqlite3'
    target.write_bytes(b'preserve')
    with pytest.raises(ShippingError): store.backup(target)
    assert target.read_bytes() == b'preserve'


def test_new_empty_record_has_no_date_guesses_and_local_path_is_outside_workspace(monkeypatch, tmp_path):
    record = Shipment(customer='미정')
    assert record.request_date == record.loading_date == record.unloading_date == ''
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path / 'local-user'))
    assert default_database_path() == tmp_path / 'local-user/UniOCR/shipping/shipments.sqlite3'
    monkeypatch.delenv('LOCALAPPDATA')
    with pytest.raises(ShippingError): default_database_path()
