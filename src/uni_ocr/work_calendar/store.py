"""Versioned calendar data, separate from shipping DB7 and notebook DB1."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
from .rules import CalendarError, Event, day, dates, occurs

APPLICATION_ID=0x57444341  # WDCA
FORMAT=1


def default_path():
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation))/'Workdori'/'calendar'/'calendar.sqlite3'


def stamp():return datetime.now().astimezone().isoformat(timespec='microseconds')


@dataclass(frozen=True)
class Occurrence:
    series: int
    version: int
    revision: int
    date: str
    event: Event
    done: bool=False
    completed_at: str=''
    archived: bool=False

    @property
    def key(self):return self.series,self.date


SCHEMA={
    'series':('id','revision','created_at'),
    'versions':('id','series_id','title','details','anchor','kind','weekday','valid_from','valid_until'),
    'completions':('series_id','day','done','completed_at','updated_at','snapshot'),
    'changes':('id','series_id','operation','changed_at','before_json','after_json'),
}


class CalendarStore:
    def __init__(self,path):
        self.path=Path(path).absolute();self.connection=None;self.missing_day='last_day'
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            self.connection=sqlite3.connect(self.path,timeout=1)
            self.connection.row_factory=sqlite3.Row
            self.connection.execute('PRAGMA foreign_keys=ON')
            with self._write():
                c=self.connection
                app=c.execute('PRAGMA application_id').fetchone()[0]
                version=c.execute('PRAGMA user_version').fetchone()[0]
                names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
                if app==0 and version==0 and not names:
                    c.execute('CREATE TABLE series(id INTEGER PRIMARY KEY AUTOINCREMENT,revision INTEGER NOT NULL,created_at TEXT NOT NULL)')
                    c.execute('CREATE TABLE versions(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),title TEXT NOT NULL,details TEXT NOT NULL,anchor TEXT NOT NULL,kind TEXT NOT NULL,weekday INTEGER NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT)')
                    c.execute('CREATE INDEX versions_window ON versions(valid_from,valid_until)')
                    c.execute('CREATE TABLE completions(series_id INTEGER NOT NULL REFERENCES series(id),day TEXT NOT NULL,done INTEGER NOT NULL CHECK(done IN (0,1)),completed_at TEXT NOT NULL,updated_at TEXT NOT NULL,snapshot TEXT NOT NULL,PRIMARY KEY(series_id,day))')
                    c.execute('CREATE INDEX completions_day ON completions(day)')
                    c.execute('CREATE TABLE changes(id INTEGER PRIMARY KEY AUTOINCREMENT,series_id INTEGER NOT NULL REFERENCES series(id),operation TEXT NOT NULL,changed_at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL)')
                    c.execute(f'PRAGMA application_id={APPLICATION_ID}');c.execute(f'PRAGMA user_version={FORMAT}')
                elif app!=APPLICATION_ID or version!=FORMAT or names!=set(SCHEMA):
                    raise CalendarError('달력 자료로 열 수 없는 파일입니다. 기존 파일은 변경하지 않았습니다.')
                for table,columns in SCHEMA.items():
                    if tuple(r[1] for r in c.execute('PRAGMA table_info('+table+')'))!=columns:
                        raise CalendarError('달력 자료 구조를 확인할 수 없습니다. 기존 자료는 변경하지 않았습니다.')
        except (sqlite3.Error,OSError,CalendarError) as exc:
            self.close()
            if isinstance(exc,CalendarError):raise
            raise CalendarError('달력 자료를 열지 못했습니다. 저장 위치와 쓰기 권한을 확인해 주세요. 기존 자료는 덮어쓰지 않았습니다.') from None

    def close(self):
        if self.connection is not None:self.connection.close();self.connection=None

    @contextmanager
    def _write(self):
        if self.connection is None:raise CalendarError('달력 자료가 닫혀 있어 저장하지 못했습니다. 입력은 유지됩니다.')
        try:
            self.connection.execute('BEGIN IMMEDIATE')
            yield self.connection
            self.connection.commit()
        except Exception as exc:
            self.connection.rollback()
            if isinstance(exc,sqlite3.Error):
                raise CalendarError('변경 내용을 저장하지 못했습니다. 기존 자료와 입력은 유지됩니다. 저장 공간과 쓰기 권한을 확인한 뒤 다시 시도해 주세요.') from None
            raise

    def _read(self,sql,parameters=()):
        if self.connection is None:raise CalendarError('달력 자료가 닫혀 있습니다. 화면을 다시 열어 주세요.')
        try:return [dict(r) for r in self.connection.execute(sql,parameters)]
        except sqlite3.Error:raise CalendarError('달력 일정을 불러오지 못했습니다. 입력은 유지됩니다. 잠시 후 다시 시도해 주세요.') from None

    def _version(self,c,series,event,first):
        return c.execute('INSERT INTO versions(series_id,title,details,anchor,kind,weekday,valid_from,valid_until) VALUES(?,?,?,?,?,?,?,NULL)',
                         (series,event.title,event.details,event.anchor,event.kind,event.weekday,first)).lastrowid

    def _history(self,c,series,operation,before,after):
        c.execute('INSERT INTO changes(series_id,operation,changed_at,before_json,after_json) VALUES(?,?,?,?,?)',
                  (series,operation,stamp(),json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))

    def add(self,event):
        event.validate()
        with self._write() as c:
            key=c.execute('INSERT INTO series(revision,created_at) VALUES(1,?)',(stamp(),)).lastrowid
            self._version(c,key,event,event.anchor)
            self._history(c,key,'create',None,asdict(event))
        return key

    def occurrences(self,first,last):
        day(first);day(last)
        if first>last:raise CalendarError('조회 날짜 범위를 다시 선택해 주세요.')
        # One bounded version query and one state query; never one query per day.
        versions=self._read('SELECT v.*,s.revision FROM versions v JOIN series s ON s.id=v.series_id WHERE v.valid_from<=? AND (v.valid_until IS NULL OR v.valid_until>=?) ORDER BY v.id',(last,first))
        states={(r['series_id'],r['day']):r for r in self._read('SELECT c.*,s.revision current_revision FROM completions c JOIN series s ON s.id=c.series_id WHERE c.day>=? AND c.day<=?',(first,last))}
        result={}
        for row in versions:
            event=Event(row['title'],row['anchor'],row['details'],row['kind'],row['weekday']).validate()
            begin=max(first,row['valid_from']);end=min(last,row['valid_until'] or last)
            if begin>end:continue  # Retired versions remain stored, not projected.
            for value in dates(event,begin,end,missing_day=self.missing_day):
                state=states.get((row['series_id'],value),{})
                result[row['series_id'],value]=Occurrence(row['series_id'],row['id'],row['revision'],value,event,bool(state.get('done')),state.get('completed_at',''))
        # A removed/rescheduled completed occurrence remains visible on its old date.
        for key,state in states.items():
            if key not in result and state['done']:
                try:
                    raw=json.loads(state['snapshot']);event=Event(**raw['event']).validate()
                    result[key]=Occurrence(key[0],raw['version'],state['current_revision'],key[1],event,True,state['completed_at'],True)
                except (ValueError,TypeError,KeyError,IndexError):
                    raise CalendarError('완료 기록을 읽지 못했습니다. 기존 자료는 변경하지 않았습니다.') from None
        return sorted(result.values(),key=lambda r:(r.date,r.series))

    def _current(self,c,item):
        if not isinstance(item,Occurrence) or type(item.series) is not int or type(item.version) is not int or item.series<=0 or item.version<=0:
            raise CalendarError('달력 목록에서 일정을 다시 선택해 주세요.')
        if not isinstance(item.event,Event):raise CalendarError('달력 목록에서 일정을 다시 선택해 주세요.')
        day(item.date);item.event.validate()
        row=c.execute('SELECT revision FROM series WHERE id=?',(item.series,)).fetchone()
        if row is None or row['revision']!=item.revision:
            raise CalendarError('이 일정이 다른 화면에서 변경되었습니다. 입력을 보관하고 달력을 새로 확인해 주세요.')
        rows=c.execute('SELECT * FROM versions WHERE id=? AND series_id=?',(item.version,item.series)).fetchall()
        if not rows:raise CalendarError('선택한 일정을 다시 확인해 주세요.')
        version=dict(rows[0])
        expected=Event(version['title'],version['anchor'],version['details'],version['kind'],version['weekday'])
        if expected!=item.event or not occurs(expected,item.date,missing_day=self.missing_day):
            raise CalendarError('선택한 일정의 내용이 변경되었습니다. 달력 목록에서 다시 선택해 주세요.')
        return version

    def set_done(self,item,done):
        if type(done) is not bool:raise CalendarError('완료 여부를 다시 선택해 주세요.')
        day(item.date)
        with self._write() as c:
            version=self._current(c,item)
            old=c.execute('SELECT * FROM completions WHERE series_id=? AND day=?',item.key).fetchone()
            active=version['valid_from']<=item.date and (version['valid_until'] is None or item.date<=version['valid_until'])
            if not active and not (item.archived and old and old['done']):
                raise CalendarError('현재 표시되는 회차만 완료 처리할 수 있습니다. 달력을 다시 확인해 주세요.')
            if bool(old and old['done'])!=item.done or (old['completed_at'] if old else '')!=item.completed_at:
                raise CalendarError('이 회차의 완료 상태가 변경되었습니다. 달력을 새로 확인해 주세요.')
            if done==item.done:return
            saved=stamp() if done else ''
            snapshot=json.dumps({'event':asdict(item.event),'version':item.version},ensure_ascii=False)
            c.execute('INSERT INTO completions VALUES(?,?,?,?,?,?) ON CONFLICT(series_id,day) DO UPDATE SET done=excluded.done,completed_at=excluded.completed_at,updated_at=excluded.updated_at,snapshot=excluded.snapshot',
                      (item.series,item.date,int(done),saved,stamp(),snapshot))
            self._history(c,item.series,'complete' if done else 'reopen',{'day':item.date,'done':item.done,'completed_at':item.completed_at},{'day':item.date,'done':done,'completed_at':saved})

    def change(self,item,event,*,scope):
        """Explicit scope, no implicit replacement of an entire recurring series."""
        self._revise(item,event,scope=scope)

    def remove(self,item,*,scope):self._revise(item,None,scope=scope)

    def _revise(self,item,event,*,scope):
        if scope!='following':raise CalendarError('선택 회차부터 이후의 변경 범위를 확인해 주세요.')
        if item.archived:raise CalendarError('보존된 완료 기록은 수정·삭제하지 않습니다. 완료 해제는 해당 회차에서 할 수 있습니다.')
        if event is not None:event.validate()
        if event is not None and item.event.kind!='once' and event.anchor<item.date and (event.anchor!=item.event.anchor or event.kind=='once'):
            raise CalendarError('선택 회차 이후 일정의 기준 날짜를 선택해 주세요. 이전 기록은 바꾸지 않습니다.')
        with self._write() as c:
            old=self._current(c,item)
            if not (old['valid_from']<=item.date and (old['valid_until'] is None or item.date<=old['valid_until'])):
                raise CalendarError('선택한 회차가 변경되었습니다. 달력을 새로 확인해 주세요.')
            cutoff=item.date
            until=(day(cutoff)-timedelta(days=1)).isoformat() if cutoff!='0001-01-01' else '0000-12-31'
            if old['kind']=='once':
                until=(day(old['valid_from'])-timedelta(days=1)).isoformat() if old['valid_from']!='0001-01-01' else '0000-12-31'
                c.execute('UPDATE versions SET valid_until=? WHERE id=?',(until,item.version))
            else:c.execute('UPDATE versions SET valid_until=? WHERE series_id=? AND (valid_until IS NULL OR valid_until>=?)',(until,item.series,cutoff))
            if event is not None:self._version(c,item.series,event,event.anchor if old['kind']=='once' else cutoff)
            c.execute('UPDATE series SET revision=revision+1 WHERE id=?',(item.series,))
            self._history(c,item.series,'edit' if event is not None else 'delete',{'version':old,'cutoff':cutoff,'scope':scope},asdict(event) if event is not None else None)
