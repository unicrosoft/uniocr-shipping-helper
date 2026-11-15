"""Export ONLY the audited synthetic 0.2.22 capture DB, read-only, for fair UI comparison."""
from pathlib import Path
import hashlib
import json
import sqlite3
import sys

ROOT=Path(__file__).resolve().parents[2]
folder=ROOT/'.local/calendar-ui-v2/before-100'
report=json.loads((folder/'create.json').read_text(encoding='utf-8'))
assert report['passed'] and report['frozen'] and not report['business_database_used']
path=folder/'calendar.sqlite3'
assert not path.is_symlink() and path.resolve().parent==folder.resolve()
before=hashlib.sha256(path.read_bytes()).hexdigest()
sys.path.insert(0,str(ROOT/'src/uni_ocr'))
from work_calendar.store import CalendarStore, APPLICATION_ID, FORMAT


class ReadOnlySnapshot:
    missing_day='last_day'

    def _read(self,query,parameters=()):
        assert query.lstrip().upper().startswith('SELECT ')
        return [dict(row) for row in self.connection.execute(query,parameters)]


snapshot=ReadOnlySnapshot()
snapshot.connection=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
snapshot.connection.row_factory=sqlite3.Row
assert snapshot.connection.execute('PRAGMA application_id').fetchone()[0]==APPLICATION_ID
assert snapshot.connection.execute('PRAGMA user_version').fetchone()[0]==FORMAT
rows=CalendarStore.occurrences(snapshot,'2026-10-26','2026-12-06')
snapshot.connection.close()
assert before==hashlib.sha256(path.read_bytes()).hexdigest()
from dataclasses import asdict
fixture={'synthetic_only':True,'baseline':'업무돌이 0.2.22 실제 EXE 캡처와 같은 자료',
         'selected_day':'2026-11-15','today':'2026-11-13','rows':[asdict(row) for row in rows]}
out=Path(__file__).with_name('baseline-fixture.json')
out.write_text(json.dumps(fixture,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'rows':len(rows),'source_unchanged':True,'real_user_database_used':False}))
