"""Explicit calendar format boundaries; never opens or migrates a database."""
from .rules import CalendarError
from .colors import COLORS
APPLICATION_ID=0x57444341
FORMAT=2
SCHEMA_V1={
    'series':('id','revision','created_at'),
    'versions':('id','series_id','title','details','anchor','kind','weekday','valid_from','valid_until'),
    'completions':('series_id','day','done','completed_at','updated_at','snapshot'),
    'changes':('id','series_id','operation','changed_at','before_json','after_json'),
}
SCHEMA={**SCHEMA_V1,'versions':SCHEMA_V1['versions']+('color_key',)}
SCHEMAS={1:SCHEMA_V1,2:SCHEMA}

def validate_schema(c,*,allow_legacy=False):
    version=c.execute('PRAGMA user_version').fetchone()[0]
    expected=SCHEMAS.get(version) if allow_legacy else SCHEMA if version==FORMAT else None
    names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
    if c.execute('PRAGMA application_id').fetchone()[0]!=APPLICATION_ID or expected is None or names!=set(expected):
        raise CalendarError('달력 자료로 열 수 없는 파일입니다. 기존 파일은 변경하지 않았습니다.')
    for table,columns in expected.items():
        if tuple(r[1] for r in c.execute('PRAGMA table_info('+table+')'))!=columns:
            raise CalendarError('달력 자료 구조를 확인할 수 없습니다. 기존 자료는 변경하지 않았습니다.')
    if version==2 and any(r[0] not in COLORS for r in c.execute('SELECT DISTINCT color_key FROM versions')):
        raise CalendarError('일정의 표시 색상을 확인할 수 없습니다. 기존 자료는 변경하지 않았습니다.')
    return version
