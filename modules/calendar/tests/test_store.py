from dataclasses import replace
import hashlib
import sqlite3
import pytest
from work_calendar.rules import Event,CalendarError,dates
from work_calendar.store import CalendarStore,APPLICATION_ID,FORMAT


def projected(event,first,last):return list(dates(event,first,last,missing_day='last_day'))


@pytest.mark.parametrize('event,first,last,expected',[
    (Event('단일','2026-11-15'),'2026-11-01','2026-11-30',['2026-11-15']),
    (Event('매일','2026-11-15',kind='daily'),'2026-11-13','2026-11-17',['2026-11-15','2026-11-16','2026-11-17']),
    (Event('매주 수','2026-11-10',kind='weekly',weekday=2),'2026-11-01','2026-11-20',['2026-11-11','2026-11-18']),
    (Event('15일','2026-01-15',kind='monthly'),'2026-02-01','2026-04-30',['2026-02-15','2026-03-15','2026-04-15']),
    (Event('말일','2024-01-01',kind='month_end'),'2024-02-01','2024-04-30',['2024-02-29','2024-03-31','2024-04-30']),
    (Event('평년 말일','2026-01-01',kind='month_end'),'2026-02-01','2026-02-28',['2026-02-28']),
    (Event('31일','2026-01-31',kind='monthly'),'2026-01-01','2026-05-31',['2026-01-31','2026-02-28','2026-03-31','2026-04-30','2026-05-31']),
    (Event('30일','2024-01-30',kind='monthly'),'2024-02-01','2024-03-31',['2024-02-29','2024-03-30']),
    (Event('29일','2026-01-29',kind='monthly'),'2026-02-01','2026-03-31',['2026-02-28','2026-03-29']),
    (Event('격월 홀수월','2026-01-31',kind='bimonthly'),'2026-02-01','2026-06-30',['2026-03-31','2026-05-31']),
    (Event('격월 짝수월','2026-12-31',kind='bimonthly'),'2027-01-01','2027-06-30',['2027-02-28','2027-04-30','2027-06-30']),
    (Event('최대날짜','9999-12-31',kind='daily'),'9999-12-31','9999-12-31',['9999-12-31']),
])
def test_repeat_dates(event,first,last,expected):assert projected(event,first,last)==expected


@pytest.fixture
def store(tmp_path):
    result=CalendarStore(tmp_path/'calendar.sqlite3')
    yield result
    result.close()


def get(store,value='2026-11-15'):return store.occurrences(value,value)[0]


def test_occurrences_lazy_no_mass_insert_and_independent_completion_reopen(store):
    store.add(Event('매월 미수 확인','2026-01-15','실제 입금 완료와 별개',kind='monthly'))
    first=get(store);store.set_done(first,True)
    done=get(store);when=done.completed_at
    assert done.done and when and not get(store,'2026-12-15').done
    assert len(store.occurrences('2026-01-01','2030-12-31'))==60
    assert store.connection.execute('SELECT count(*) FROM versions').fetchone()[0]==1
    assert store.connection.execute('SELECT count(*) FROM completions').fetchone()[0]==1
    path=store.path;store.close();again=CalendarStore(path)
    try:
        assert get(again).completed_at==when
        again.set_done(get(again),False);assert not get(again).done
        assert again.connection.execute('SELECT count(*) FROM changes').fetchone()[0]==3
    finally:again.close()


def test_following_edit_preserves_prior_month_and_anchor_after_feb_clamp(store):
    store.add(Event('기존31일','2026-01-31','원문 내용',kind='monthly'))
    jan=get(store,'2026-01-31');store.set_done(jan,True);before=get(store,'2026-01-31')
    feb=get(store,'2026-02-28');store.change(feb,replace(feb.event,title='수정31일'),scope='following')
    assert get(store,'2026-01-31').event.title=='기존31일'
    assert get(store,'2026-01-31').completed_at==before.completed_at
    assert get(store,'2026-02-28').event.title=='수정31일'
    assert get(store,'2026-03-31').event.anchor=='2026-01-31'
    assert not store.occurrences('2026-03-28','2026-03-28')


def test_bimonthly_edit_keeps_phase_and_no_duplicate(store):
    store.add(Event('격월 역발행','2026-12-31',kind='bimonthly'))
    feb=get(store,'2027-02-28');store.change(feb,replace(feb.event,details='수정'),scope='following')
    rows=store.occurrences('2027-01-01','2027-06-30')
    assert [r.date for r in rows]==['2027-02-28','2027-04-30','2027-06-30']
    assert all(r.event.anchor=='2026-12-31' for r in rows)


def test_delete_following_preserves_past_and_completed_future_record(store):
    store.add(Event('반복','2026-01-15',kind='monthly'))
    later=get(store,'2026-12-15');store.set_done(later,True);saved=get(store,'2026-12-15')
    store.remove(get(store),scope='following')
    assert get(store,'2026-10-15').event.title=='반복'
    assert not store.occurrences('2026-11-01','2026-11-30')
    archived=get(store,'2026-12-15');assert archived.archived and archived.done and archived.completed_at==saved.completed_at
    with pytest.raises(CalendarError):store.remove(archived,scope='following')
    store.set_done(archived,False)
    assert not store.occurrences('2026-12-15','2026-12-15')
    assert store.connection.execute('SELECT count(*) FROM changes').fetchone()[0]==4


def test_oneoff_edit_can_move_earlier_without_duplicate_and_done_snapshot_preserved(store):
    store.add(Event('한 번','2026-11-15','원문'));item=get(store);store.set_done(item,True)
    item=get(store);store.change(item,replace(item.event,anchor='2026-11-13',title='옮김'),scope='following')
    rows=store.occurrences('2026-11-01','2026-11-30')
    assert [(r.date,r.event.title,r.archived,r.done) for r in rows]==[('2026-11-13','옮김',False,False),('2026-11-15','한 번',True,True)]


def test_failed_save_completion_delete_are_atomic_and_retryable(store):
    store.add(Event('보존','2026-11-15'));item=get(store)
    before=list(store.connection.iterdump())
    store.connection.execute("CREATE TRIGGER fail_log BEFORE INSERT ON changes BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    for operation in (lambda:store.add(Event('실패','2026-11-16')),lambda:store.set_done(item,True),
                      lambda:store.change(item,replace(item.event,title='실패'),scope='following'),lambda:store.remove(item,scope='following')):
        with pytest.raises(CalendarError,match='저장하지 못'):operation()
        assert get(store)==item
        assert store.connection.execute('SELECT count(*) FROM series').fetchone()[0]==1
    store.connection.execute('DROP TRIGGER fail_log');store.connection.commit()
    assert list(store.connection.iterdump())==before
    store.set_done(item,True);assert get(store).done


def test_stale_edit_and_completion_do_not_overwrite_newer_data(store):
    store.add(Event('보존','2026-11-15'));stale=get(store)
    store.set_done(stale,True)
    with pytest.raises(CalendarError):store.set_done(stale,True)
    store.change(get(store),replace(stale.event,title='새 값'),scope='following')
    with pytest.raises(CalendarError):store.change(stale,replace(stale.event,title='덮어쓰기'),scope='following')
    assert get(store).event.title=='새 값' and get(store).done


@pytest.mark.parametrize('values',[{'title':' '},{'anchor':'2026-02-30'},{'anchor':'26-01-01'}, {'details':None},{'kind':'unknown'},{'weekday':True}])
def test_invalid_input_never_creates_records(store,values):
    with pytest.raises(CalendarError):store.add(replace(Event('일정','2026-11-15'),**values))
    assert store.occurrences('2026-11-01','2026-11-30')==[]


@pytest.mark.parametrize('version,app',[(7,1234),(1,0x57444A52),(2,APPLICATION_ID),(FORMAT+1,APPLICATION_ID),(1,APPLICATION_ID)])
def test_foreign_and_future_formats_are_refused_without_modification(tmp_path,version,app):
    path=tmp_path/'foreign.db'
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE private_data(text TEXT)');c.execute("INSERT INTO private_data VALUES('synthetic only')")
        c.execute(f'PRAGMA user_version={version}');c.execute(f'PRAGMA application_id={app}')
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(CalendarError):CalendarStore(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==before


def test_same_titles_are_distinct_and_query_has_no_writes(store):
    for _ in range(3):store.add(Event('동일 제목','2026-11-15'))
    before=store.connection.total_changes;rows=store.occurrences('2026-11-01','2026-11-30')
    assert len({r.series for r in rows})==3 and store.connection.total_changes==before
    store.close()
    with pytest.raises(CalendarError):store.add(Event('닫힌 DB','2026-11-15'))


def test_foreign_occurrence_payload_and_inactive_date_cannot_create_completion(store):
    store.add(Event('실제 연결 일정','2026-11-15'));item=get(store)
    for forged in (replace(item,event=replace(item.event,title='다른 내용')),
                   replace(item,date='2026-11-16'),replace(item,series=True),replace(item,event=None)):
        with pytest.raises(CalendarError):store.set_done(forged,True)
    assert not get(store).done


def test_logically_corrupt_stored_data_is_reported_instead_of_guessed(store):
    store.add(Event('보존','2026-11-15'))
    store.connection.execute("UPDATE versions SET kind='corrupt'");store.connection.commit()
    with pytest.raises(CalendarError):store.occurrences('2026-11-01','2026-11-30')


def test_new_recurring_anchor_cannot_silently_change_past_occurrences(store):
    store.add(Event('15일','2026-01-15',kind='monthly'));item=get(store)
    with pytest.raises(CalendarError):store.change(item,replace(item.event,anchor='2026-11-14'),scope='following')
    with pytest.raises(CalendarError):store.change(item,replace(item.event,kind='once'),scope='following')
    assert get(store).event==item.event


def test_corrupt_file_is_not_reinitialized(tmp_path):
    path=tmp_path/'corrupt.sqlite3';raw=b'synthetic invalid database bytes';path.write_bytes(raw)
    with pytest.raises(CalendarError):CalendarStore(path)
    assert path.read_bytes()==raw
