from dataclasses import replace, asdict
import json
import sqlite3
import hashlib
from pathlib import Path
import pytest
from work_calendar.rules import Event, CalendarError
from work_calendar.store import CalendarStore, APPLICATION_ID


def legacy(path):
    with sqlite3.connect(path) as c:
        c.executescript("""
CREATE TABLE series(id INTEGER PRIMARY KEY AUTOINCREMENT,revision INTEGER NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE versions(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),title TEXT NOT NULL,details TEXT NOT NULL,anchor TEXT NOT NULL,kind TEXT NOT NULL,weekday INTEGER NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT);
CREATE INDEX versions_window ON versions(valid_from,valid_until);
CREATE TABLE completions(series_id INTEGER NOT NULL REFERENCES series(id),day TEXT NOT NULL,done INTEGER NOT NULL CHECK(done IN (0,1)),completed_at TEXT NOT NULL,updated_at TEXT NOT NULL,snapshot TEXT NOT NULL,PRIMARY KEY(series_id,day));
CREATE INDEX completions_day ON completions(day);
CREATE TABLE changes(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),operation TEXT NOT NULL,changed_at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL);
""")
        c.execute(f'PRAGMA application_id={APPLICATION_ID}');c.execute('PRAGMA user_version=1')
        for n,kind,anchor,until in [(1,'monthly','2026-01-15',None),(2,'once','2026-11-10','2026-11-09')]:
            raw=dict(title='합성 '+str(n),details='원문 <b>그대로</b>',anchor=anchor,kind=kind,weekday=0)
            c.execute('INSERT INTO series VALUES(?,1,?)',(n,'old-created'))
            c.execute('INSERT INTO versions VALUES(?,?,?,?,?,?,?,?,?)',(n,n,raw['title'],raw['details'],anchor,kind,0,anchor,until))
            day='2026-11-15' if n==1 else anchor
            c.execute('INSERT INTO completions VALUES(?,?,1,?,?,?)',(n,day,'old-completed','old-updated',json.dumps(dict(event=raw,version=n),ensure_ascii=False)))
            c.execute('INSERT INTO changes VALUES(?,?,?, ?,?,?)',(n,n,'create','old-history','null',json.dumps(raw,ensure_ascii=False)))
    return path


def data(path,table):
    with sqlite3.connect(path) as c:return c.execute('SELECT * FROM '+table+' ORDER BY 1').fetchall()


def test_color_change_following_keeps_past_done_snapshot_and_reopens(tmp_path):
    path=tmp_path/'calendar.db';s=CalendarStore(path)
    s.add(Event('월간','2026-01-15',kind='monthly',color_key='yellow'))
    item=s.occurrences('2026-11-15','2026-11-15')[0];s.set_done(item,True)
    complete=data(path,'completions');history=data(path,'changes')
    dec=s.occurrences('2026-12-15','2026-12-15')[0];s.change(dec,replace(dec.event,color_key='blue'),scope='following');s.close()
    s=CalendarStore(path)
    try:
        nov=s.occurrences('2026-11-15','2026-11-15')[0];dec=s.occurrences('2026-12-15','2026-12-15')[0]
        assert nov.event.color_key=='yellow' and nov.done and dec.event.color_key=='blue' and not dec.done
        assert nov.event.anchor==dec.event.anchor=='2026-01-15'
        assert data(path,'completions')==complete and data(path,'changes')[:len(history)]==history
        assert json.loads(data(path,'changes')[-1][-1])['color_key']=='blue'
    finally:s.close()


def test_migration_backups_original_and_preserves_legacy_snapshots(tmp_path):
    path=legacy(tmp_path/'calendar.db');old={t:data(path,t) for t in ['series','versions','completions','changes']}
    s=CalendarStore(path)
    try:
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==2
        backup=s.migration_backup;assert backup.is_file()
        with sqlite3.connect(backup) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==1
        assert all(data(backup,t)==v for t,v in old.items())
        assert data(path,'completions')==old['completions'] and data(path,'changes')==old['changes']
        assert [r[:-1] for r in data(path,'versions')]==old['versions']
        rows=s.occurrences('2026-11-10','2026-11-15');assert all(r.event.color_key=='blue' for r in rows)
        assert any(r.archived and r.done for r in rows)
        digest=hashlib.sha256(backup.read_bytes()).hexdigest()
        meta=json.loads(backup.with_suffix('.json').read_text(encoding='utf-8'));assert meta['sha256']==digest
    finally:s.close()
    again=CalendarStore(path);assert again.migration_backup is None;again.close()


def test_backup_failure_stops_migration_without_changes(tmp_path,monkeypatch):
    from work_calendar import migration
    path=legacy(tmp_path/'calendar.db');before=path.read_bytes()
    def fail(*args):raise OSError('injected backup failure')
    monkeypatch.setattr(migration,'publish_backup',fail)
    with pytest.raises(CalendarError):CalendarStore(path)
    assert path.read_bytes()==before


def test_upgrade_failure_rolls_back_and_keeps_backup(tmp_path,monkeypatch):
    from work_calendar import migration
    path=legacy(tmp_path/'calendar.db');before=path.read_bytes();original=migration.apply_upgrade
    def fail(c):original(c);raise OSError('injected after DDL')
    monkeypatch.setattr(migration,'apply_upgrade',fail)
    with pytest.raises(CalendarError):CalendarStore(path)
    assert path.read_bytes()==before
    assert len(list(tmp_path.glob('*.before-v2-*.sqlite3')))==1


@pytest.mark.parametrize('value',['red','#F4D76B','',None,3])
def test_invalid_color_does_not_write(tmp_path,value):
    s=CalendarStore(tmp_path/'calendar.db')
    try:
        with pytest.raises(CalendarError):s.add(Event('합성','2026-11-15',color_key=value))
        assert not s.occurrences('2026-11-01','2026-11-30')
    finally:s.close()


@pytest.mark.parametrize('stage',['backup','ddl'])
def test_process_interruption_recovers_original_transaction(tmp_path,stage):
    import subprocess,sys,os
    path=legacy(tmp_path/'calendar.db');before={t:data(path,t) for t in ['series','versions','completions','changes']}
    helper="""
import sys,os
from pathlib import Path
from work_calendar import migration
from work_calendar.store import CalendarStore
if sys.argv[2]=='backup':
    original=migration.publish_backup
    def stop(path):
        original(path);os._exit(77)
    migration.publish_backup=stop
else:
    original=migration.apply_upgrade
    def stop(c):
        original(c);os._exit(77)
    migration.apply_upgrade=stop
CalendarStore(Path(sys.argv[1]))
"""
    env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[3]/'src/uni_ocr')}
    result=subprocess.run([sys.executable,'-c',helper,str(path),stage],env=env,capture_output=True,timeout=20)
    assert result.returncode==77,result.stderr.decode(errors='replace')
    with sqlite3.connect(path) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==1
    assert all(data(path,t)==v for t,v in before.items())
    assert list(tmp_path.glob('*.before-v2-*.sqlite3'))
    s=CalendarStore(path);assert s.connection.execute('PRAGMA user_version').fetchone()[0]==2;s.close()


def test_migration_holds_writer_lock_during_backup(tmp_path,monkeypatch):
    from work_calendar import migration
    path=legacy(tmp_path/'calendar.db');original=migration.publish_backup;attempts=[]
    def backup(p):
        from contextlib import closing
        with closing(sqlite3.connect(p,timeout=.02)) as other:
            with pytest.raises(sqlite3.OperationalError):other.execute("INSERT INTO series(revision,created_at) VALUES(1,'external')")
        attempts.append(True);return original(p)
    monkeypatch.setattr(migration,'publish_backup',backup)
    s=CalendarStore(path)
    try:assert attempts==[True] and len(data(path,'series'))==2
    finally:s.close()
