from contextlib import closing
from dataclasses import replace
from pathlib import Path
import json,sqlite3,hashlib
import pytest
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from workspace_backup.inspection import inspect_archive
from workspace_backup.format import validate
from work_calendar.store import CalendarStore
from work_calendar.rules import Event

def point(paths,tmp_path):
    return WorkspaceBackups(paths,tmp_path/'color-backups').create(paths['settings'].read_bytes(),purpose='manual')['path']

def make_old(paths):
    # A synthetic format1 fixture only. No actual user database is opened.
    s=CalendarStore(paths['calendar']);r=s.occurrences('2026-11-30','2026-11-30')[0];s.set_done(r,True);s.close()
    with closing(sqlite3.connect(paths['calendar'])) as c:
        c.execute('ALTER TABLE versions DROP COLUMN color_key');c.execute('PRAGMA user_version=1')
        def prune(v):
            if isinstance(v,dict):return {k:prune(x) for k,x in v.items() if k!='color_key'}
            if isinstance(v,list):return [prune(x) for x in v]
            return v
        for table,cols in [('completions',['snapshot']),('changes',['before_json','after_json'])]:
            for col in cols:
                for rowid,value in c.execute('SELECT rowid,'+col+' FROM '+table).fetchall():c.execute('UPDATE '+table+' SET '+col+'=? WHERE rowid=?',(json.dumps(prune(json.loads(value)),ensure_ascii=False),rowid))
        c.commit()
    validate(paths['calendar'],'calendar')


def test_old_integrated_archive_inspect_restore_then_migrate_keeps_history(paths,tmp_path):
    make_old(paths);old=paths['calendar'].read_bytes();archive=point(paths,tmp_path);archive_hash=hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    assert inspect_archive(paths,archive)['valid'] and paths['calendar'].read_bytes()==old
    with closing(sqlite3.connect(paths['calendar'])) as c:before=c.execute('SELECT * FROM completions').fetchall();history=c.execute('SELECT * FROM changes').fetchall()
    s=CalendarStore(paths['calendar']);s.add(Event('새 합성','2026-11-15',color_key='pink'));s.close()
    restore(paths,archive)
    with closing(sqlite3.connect(paths['calendar'])) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==1
    s=CalendarStore(paths['calendar'])
    try:
        assert s.migration_backup and s.connection.execute('PRAGMA user_version').fetchone()[0]==2
        assert [tuple(r) for r in s.connection.execute('SELECT * FROM completions')]==before
        assert [tuple(r) for r in s.connection.execute('SELECT * FROM changes')]==history
        assert all(r.event.color_key=='blue' for r in s.occurrences('2026-11-01','2026-11-30'))
    finally:s.close()
    assert hashlib.sha256(Path(archive).read_bytes()).hexdigest()==archive_hash


def test_new_colors_restore_and_failed_old_restore_rolls_back(paths,tmp_path):
    s=CalendarStore(paths['calendar']);s.add(Event('색상 반복','2026-01-15',kind='monthly',color_key='yellow'));nov=next(r for r in s.occurrences('2026-11-15','2026-11-15') if r.event.title=='색상 반복');s.set_done(nov,True)
    dec=next(r for r in s.occurrences('2026-12-15','2026-12-15') if r.series==nov.series);s.change(dec,replace(dec.event,color_key='blue'),scope='following');s.close()
    current=point(paths,tmp_path)
    make_old(paths);old=point(paths,tmp_path);restore(paths,current)
    before={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}
    def fail(step):
        if step=='calendar':raise RuntimeError('injected mid restore')
    with pytest.raises(RuntimeError):restore(paths,old,checkpoint=fail)
    assert before=={k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}
    s=CalendarStore(paths['calendar'])
    try:
        nov=next(r for r in s.occurrences('2026-11-15','2026-11-15') if r.event.title=='색상 반복');dec=next(r for r in s.occurrences('2026-12-15','2026-12-15') if r.series==nov.series)
        assert nov.done and nov.event.color_key=='yellow' and dec.event.color_key=='blue'
    finally:s.close()
