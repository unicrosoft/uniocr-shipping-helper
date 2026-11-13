"""A separate, versioned notebook database; never opens or migrates shipping data."""
from datetime import date, datetime
from pathlib import Path
import sqlite3

APPLICATION_ID = 0x57444A52  # WDJR, distinct from the shipping repository.
FORMAT = 1


class JournalError(Exception):
    """Safe user-facing message, without SQL, paths or note contents."""


def default_path():
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)) / 'Workdori' / 'journal' / 'work-journal.sqlite3'


def content(value):
    if not isinstance(value, str) or not value.strip():
        raise JournalError('내용을 입력해 주세요. 빈 내용은 저장하지 않습니다.')
    return value


def day_value(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError()
    except (TypeError, ValueError):
        raise JournalError('기록 날짜를 다시 선택해 주세요.') from None
    return value


def identifier(value):
    if type(value) is not int or value <= 0:
        raise JournalError('목록에서 항목을 다시 선택해 주세요.')
    return value


def now():
    return datetime.now().astimezone().isoformat(timespec='microseconds')


class JournalStore:
    def __init__(self, path):
        self.path = Path(path).absolute()
        self.connection = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.connection = sqlite3.connect(self.path, timeout=1.0)
            self.connection.row_factory = sqlite3.Row
            c = self.connection
            # Lock the format check and first creation together, including two openers.
            c.execute('BEGIN IMMEDIATE')
            app = c.execute('PRAGMA application_id').fetchone()[0]
            version = c.execute('PRAGMA user_version').fetchone()[0]
            names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if app == 0 and version == 0 and not names:
                c.execute('CREATE TABLE todos (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL CHECK(length(trim(text))>0), done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1)), created_at TEXT NOT NULL, updated_at TEXT NOT NULL)')
                c.execute('CREATE TABLE entries (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, text TEXT NOT NULL CHECK(length(trim(text))>0), created_at TEXT NOT NULL, updated_at TEXT NOT NULL)')
                c.execute('CREATE INDEX entries_day_id ON entries(day,id)')
                c.execute(f'PRAGMA application_id={APPLICATION_ID}')
                c.execute(f'PRAGMA user_version={FORMAT}')
            elif app != APPLICATION_ID or version != FORMAT or names != {'todos', 'entries'}:
                raise JournalError('업무일지 자료로 열 수 없는 파일입니다. 기존 파일은 변경하지 않았습니다.')
            for table, expected in [('todos', ['id','text','done','created_at','updated_at']),
                                    ('entries', ['id','day','text','created_at','updated_at'])]:
                if [r[1] for r in c.execute('PRAGMA table_info('+table+')')] != expected:
                    raise JournalError('업무일지 자료의 구조를 확인할 수 없습니다. 기존 파일은 변경하지 않았습니다.')
            c.commit()
        except (sqlite3.Error, OSError, JournalError) as exc:
            if self.connection is not None:
                self.connection.rollback()
                self.close()
            if isinstance(exc, JournalError):
                raise
            raise JournalError('업무일지 자료를 열지 못했습니다. 저장 위치와 쓰기 권한을 확인한 뒤 다시 열어 주세요. 기존 자료를 덮어쓰지 않았습니다.') from None

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _read(self, sql, parameters=()):
        try:
            if self.connection is None:
                raise JournalError('업무일지 자료가 닫혀 있습니다. 화면을 다시 열어 주세요.')
            return [dict(row) for row in self.connection.execute(sql, parameters)]
        except sqlite3.Error:
            raise JournalError('목록을 불러오지 못했습니다. 입력 내용은 유지됩니다. 잠시 후 다시 시도해 주세요.') from None

    def _write(self, sql, parameters, *, existing=False):
        try:
            if self.connection is None:
                raise JournalError('업무일지 자료가 닫혀 있어 저장하지 못했습니다. 입력 내용은 유지됩니다.')
            with self.connection:
                cursor = self.connection.execute(sql, parameters)
                if existing and cursor.rowcount != 1:
                    raise JournalError('선택한 항목이 없어 저장하지 못했습니다. 입력을 보관한 뒤 목록을 다시 열어 주세요.')
                return cursor.lastrowid
        except sqlite3.Error:
            raise JournalError('변경 내용을 저장하지 못했습니다. 기존 저장 내용과 입력은 유지됩니다. 저장 공간과 쓰기 권한을 확인한 뒤 다시 시도해 주세요.') from None

    def todos(self):
        return self._read('SELECT * FROM todos ORDER BY id')

    def add_todo(self, text):
        stamp = now()
        return self._write('INSERT INTO todos(text,done,created_at,updated_at) VALUES (?,0,?,?)', (content(text), stamp, stamp))

    def edit_todo(self, key, text):
        self._write('UPDATE todos SET text=?,updated_at=? WHERE id=?', (content(text), now(), identifier(key)), existing=True)

    def set_done(self, key, done):
        if type(done) is not bool:
            raise JournalError('완료 여부를 다시 선택해 주세요.')
        self._write('UPDATE todos SET done=?,updated_at=? WHERE id=?', (int(done), now(), identifier(key)), existing=True)

    def delete_todo(self, key):
        self._write('DELETE FROM todos WHERE id=?', (identifier(key),), existing=True)

    def entries(self, day):
        return self._read('SELECT * FROM entries WHERE day=? ORDER BY id', (day_value(day),))

    def add_entry(self, day, text):
        stamp = now()
        return self._write('INSERT INTO entries(day,text,created_at,updated_at) VALUES (?,?,?,?)', (day_value(day), content(text), stamp, stamp))

    def edit_entry(self, key, text):
        # Editing content does not move a saved record to a different date.
        self._write('UPDATE entries SET text=?,updated_at=? WHERE id=?', (content(text), now(), identifier(key)), existing=True)

    def delete_entry(self, key):
        self._write('DELETE FROM entries WHERE id=?', (identifier(key),), existing=True)
