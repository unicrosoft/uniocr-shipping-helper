import hashlib
import sqlite3
from datetime import date
import pytest
from work_journal.store import JournalStore, JournalError, APPLICATION_ID


@pytest.fixture
def store(tmp_path):
    result=JournalStore(tmp_path/'journal.sqlite3')
    yield result
    result.close()


def test_todo_lifecycle_stable_order_and_reopen(store):
    first=store.add_todo('합성 업무 A'); second=store.add_todo('합성 업무 B')
    store.set_done(first,True); store.edit_todo(first,'수정한 합성 업무')
    assert [(r['id'],r['text'],r['done']) for r in store.todos()]==[(first,'수정한 합성 업무',1),(second,'합성 업무 B',0)]
    store.close(); reopened=JournalStore(store.path)
    try:
        assert reopened.todos()[0]['done']==1
        reopened.set_done(first,False); reopened.delete_todo(second)
        third=reopened.add_todo('C')
        assert third>second and [r['id'] for r in reopened.todos()]==[first,third]
        assert reopened.todos()[0]['done']==0
    finally:reopened.close()


def test_multiple_entries_same_day_edit_only_one_and_past_day(store):
    text='첫 기록\n  합성 문장과 공백 보존\n'
    a=store.add_entry('2020-02-29',text); b=store.add_entry('2020-02-29','둘째 기록')
    c=store.add_entry(date.today().isoformat(),'오늘 기록')
    store.edit_entry(b,'둘째 기록 수정')
    assert [r['text'] for r in store.entries('2020-02-29')]==[text,'둘째 기록 수정']
    assert store.entries(date.today().isoformat())[0]['id']==c
    store.close(); reopened=JournalStore(store.path)
    try:
        assert reopened.entries('2020-02-29')[0]['text']==text
        reopened.delete_entry(a)
        assert [r['id'] for r in reopened.entries('2020-02-29')]==[b]
    finally:reopened.close()


@pytest.mark.parametrize('text',['',' ','\n\t','\u3000'])
def test_empty_content_rejected_without_writes(store,text):
    for call in (lambda:store.add_todo(text),lambda:store.add_entry('2026-11-12',text)):
        with pytest.raises(JournalError):call()
    assert store.todos()==[] and store.entries('2026-11-12')==[]


@pytest.mark.parametrize('value',['2026-02-29','2026-1-2','not-a-date','2026-11-12 OR 1=1',None])
def test_invalid_dates_rejected(store,value):
    with pytest.raises(JournalError):store.add_entry(value,'합성 기록')
    assert store.entries('2026-11-12')==[]


def test_parameterized_text_and_edit_failure_preserve_old_rows(store):
    text="'); DROP TABLE todos;-- <script>합성</script>"
    key=store.add_todo(text); note=store.add_entry('2026-11-12',text)
    assert store.todos()[0]['text']==text and store.entries('2026-11-12')[0]['text']==text
    for call in (lambda:store.edit_todo(key,' '),lambda:store.edit_entry(note,' '),lambda:store.edit_entry(99999,'없는 기록')):
        with pytest.raises(JournalError):call()
    assert store.todos()[0]['text']==text and store.entries('2026-11-12')[0]['text']==text


def test_sqlite_write_denial_is_failure_and_existing_values_remain(store):
    key=store.add_todo('기존 업무'); note=store.add_entry('2026-11-12','기존 기록')
    store.connection.execute('PRAGMA query_only=ON')
    for call in (lambda:store.add_todo('실패'),lambda:store.set_done(key,True),lambda:store.edit_todo(key,'실패'),
                 lambda:store.delete_todo(key),lambda:store.add_entry('2026-11-12','실패'),
                 lambda:store.edit_entry(note,'실패'),lambda:store.delete_entry(note)):
        with pytest.raises(JournalError,match='저장하지 못했습니다'):call()
    assert store.todos()[0]['text']=='기존 업무' and store.todos()[0]['done']==0
    assert store.entries('2026-11-12')[0]['text']=='기존 기록'


@pytest.mark.parametrize('key',[True,0,-1,'1 OR 1=1'])
def test_bad_identifiers_cannot_target_other_rows(store,key):
    store.add_todo('유지')
    with pytest.raises(JournalError):store.delete_todo(key)
    assert len(store.todos())==1


@pytest.mark.parametrize('version',[0,7,99])
def test_foreign_and_future_files_are_not_migrated(tmp_path,version):
    path=tmp_path/'foreign.sqlite3'
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE foreign_data(text TEXT)');c.execute('INSERT INTO foreign_data VALUES (?)',('변경 금지',))
        c.execute(f'PRAGMA user_version={version}')
    before=path.read_bytes()
    with pytest.raises(JournalError):JournalStore(path)
    assert path.read_bytes()==before


def test_own_future_version_refused_and_read_after_close_is_explicit(store):
    store.add_todo('유지');store.connection.execute('PRAGMA user_version=2');store.connection.commit();store.close()
    before=store.path.read_bytes()
    with pytest.raises(JournalError):JournalStore(store.path)
    assert store.path.read_bytes()==before
    with pytest.raises(JournalError):store.todos()


def test_separate_database_does_not_touch_synthetic_shipping_format7(tmp_path):
    shipping=tmp_path/'shipping.sqlite3'
    with sqlite3.connect(shipping) as c:
        c.execute('PRAGMA user_version=7');c.execute('CREATE TABLE shipments(id INTEGER,text TEXT)');c.execute("INSERT INTO shipments VALUES (1,'출고 합성 자료')")
    before=hashlib.sha256(shipping.read_bytes()).hexdigest()
    journal=JournalStore(tmp_path/'notebook'/'journal.sqlite3')
    journal.add_todo('별도 업무');journal.add_entry('2026-11-12','별도 기록');journal.close()
    assert hashlib.sha256(shipping.read_bytes()).hexdigest()==before


def test_corrupt_file_and_unwritable_parent_are_explicit(tmp_path):
    path=tmp_path/'broken.sqlite3';path.write_bytes(b'not a database')
    with pytest.raises(JournalError):JournalStore(path)
    assert path.read_bytes()==b'not a database'
    parent=tmp_path/'not-a-directory';parent.write_text('유지',encoding='utf8')
    with pytest.raises(JournalError):JournalStore(parent/'journal.sqlite3')
    assert parent.read_text(encoding='utf8')=='유지'
