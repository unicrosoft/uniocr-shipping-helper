"""Opt-in synthetic format1 fixture and real backup/restore color checks."""
from contextlib import closing
from pathlib import Path
from dataclasses import replace
import sqlite3,json
from .schema import APPLICATION_ID


def prepare_legacy(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():raise ValueError('Use a new synthetic calendar fixture')
    with closing(sqlite3.connect(path)) as c:
        c.executescript("""
CREATE TABLE series(id INTEGER PRIMARY KEY AUTOINCREMENT,revision INTEGER NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE versions(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),title TEXT NOT NULL,details TEXT NOT NULL,anchor TEXT NOT NULL,kind TEXT NOT NULL,weekday INTEGER NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT);
CREATE INDEX versions_window ON versions(valid_from,valid_until);
CREATE TABLE completions(series_id INTEGER NOT NULL REFERENCES series(id),day TEXT NOT NULL,done INTEGER NOT NULL CHECK(done IN (0,1)),completed_at TEXT NOT NULL,updated_at TEXT NOT NULL,snapshot TEXT NOT NULL,PRIMARY KEY(series_id,day));
CREATE INDEX completions_day ON completions(day);
CREATE TABLE changes(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),operation TEXT NOT NULL,changed_at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL);
""")
        e=dict(title='색상 전환 이전 완료 · 합성',anchor='2024-02-29',details='보존할 합성 원문',kind='once',weekday=0)
        c.execute('INSERT INTO series VALUES(1,1,?)',('legacy-created',))
        c.execute('INSERT INTO versions VALUES(1,1,?,?,?,?,?,?,?)',(e['title'],e['details'],e['anchor'],e['kind'],0,e['anchor'],'2024-02-28'))
        c.execute('INSERT INTO completions VALUES(1,?,1,?,?,?)',(e['anchor'],'legacy-completed','legacy-updated',json.dumps(dict(event=e,version=1),ensure_ascii=False)))
        c.execute('INSERT INTO changes VALUES(1,1,?,?,?,?)',('create','legacy-history','null',json.dumps(e,ensure_ascii=False)))
        c.execute(f'PRAGMA application_id={APPLICATION_ID}');c.execute('PRAGMA user_version=1');c.commit()


def roundtrip(root,check):
    from shipping_store import ShippingStore,Shipment
    from work_journal.store import JournalStore
    from workspace_backup.format import targets,connection,validate
    from workspace_backup.service import WorkspaceBackups
    from workspace_backup.restore import restore
    from daily_backup import digest
    from .store import CalendarStore
    from .rules import Event
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    paths=targets(root/'shipping.db',root/'journal.db',root/'calendar.db',root/'settings.ini')
    s=ShippingStore(paths['shipping']);s.save(Shipment(customer='합성 색상 복원',shipping_company='jiwoo'));s.close()
    j=JournalStore(paths['journal']);j.add_todo('합성 보존');j.close();paths['settings'].write_bytes(b'[synthetic]\ncolor=fixture\n')
    prepare_legacy(paths['calendar']);original=paths['calendar'].read_bytes()
    service=WorkspaceBackups(paths,root/'backups');old=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    check(paths['calendar'].read_bytes()==original,'legacy backup inspection never migrates original')
    store=CalendarStore(paths['calendar']);check(store.migration_backup is not None,'EXE creates verified migration backup')
    archived=store.occurrences('2024-02-29','2024-02-29')[0];check(archived.archived and archived.done and archived.completed_at=='legacy-completed' and archived.event.color_key=='blue','legacy completion snapshot preserved with blue default')
    store.add(Event('합성 색상 반복','2026-01-15',kind='monthly',color_key='yellow'))
    nov=store.occurrences('2026-11-15','2026-11-15')[0];store.set_done(nov,True);completed=store.occurrences('2026-11-15','2026-11-15')[0].completed_at
    dec=store.occurrences('2026-12-15','2026-12-15')[0];store.change(dec,replace(dec.event,color_key='blue'),scope='following');store.close()
    new=service.create(paths['settings'].read_bytes(),purpose='manual')['path'];checksum=digest(Path(old));restore(paths,old)
    with closing(connection(paths['calendar'],readonly=True)) as c:check(c.execute('PRAGMA user_version').fetchone()[0]==1,'old integrated archive restores exact format1')
    store=CalendarStore(paths['calendar']);check(store.migration_backup is not None and not store.occurrences('2026-11-15','2026-11-15'),'restored format1 migrates safely without later entries');store.close()
    restore(paths,new);store=CalendarStore(paths['calendar'])
    try:
        nov=store.occurrences('2026-11-15','2026-11-15')[0];dec=store.occurrences('2026-12-15','2026-12-15')[0]
        check(nov.event.color_key=='yellow' and nov.done and nov.completed_at==completed and dec.event.color_key=='blue' and not dec.done,'new integrated archive restores version colors and exact completion time')
    finally:store.close()
    check(digest(Path(old))==checksum,'old archive bytes unchanged after restore and migration')
    validate(paths['calendar'],'calendar')
