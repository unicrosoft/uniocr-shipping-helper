"""User-approved, exact-match classification rules in the existing local shipping DB."""
from dataclasses import dataclass
from datetime import datetime
import re
from uuid import uuid4

from .shipping_store import ShippingError, timestamp
from .classification_contracts import ALIASES, LABELS, normalized


TABLES = {
    'classification_dictionary_meta': {'version'},
    'classification_dictionary_entries': {'id','kind','expression','target','revision','created_at','updated_at'},
}
DESTINATION_TABLES = {
    'destination_dictionary_meta': {'version'},
    'destination_dictionary_entries': TABLES['classification_dictionary_entries'],
}
KINDS = {'label':'항목명', 'customer':'거래처 표현', 'destination':'하차지 표현'}


def destination_key(value):
    return normalized(value).lstrip(' *★•·-')


def _table(kind):
    return 'destination_dictionary_entries' if kind=='destination' else 'classification_dictionary_entries'


@dataclass(frozen=True)
class DictionaryEntry:
    id: str
    kind: str
    expression: str
    target: str
    revision: int
    created_at: str
    updated_at: str


def validate_values(kind, expression, target):
    if not isinstance(kind,str) or kind not in KINDS or not isinstance(expression,str) or not isinstance(target,str):
        raise ShippingError('사전 종류와 표현을 다시 확인해 주세요.')
    expression = normalized(expression)
    target = normalized(target)
    if kind=='destination':expression=destination_key(expression)
    if not expression or not target:
        raise ShippingError('반복되는 표현과 연결할 항목 또는 확인한 값을 입력해 주세요.')
    if kind == 'label':
        if target not in LABELS:
            raise ShippingError('연결할 분류 항목을 선택해 주세요.')
        if any(c in expression for c in ':：'):
            raise ShippingError('항목명은 콜론(:)을 제외하고 입력해 주세요.')
        if expression in ALIASES:
            raise ShippingError('이미 기본 항목명으로 등록된 표현입니다. 기본 분류는 변경하지 않았습니다.')
    elif kind=='customer' and expression == target:
        raise ShippingError('원래 표현과 표준 거래처명이 같습니다. 다른 표현을 연결할 때 등록해 주세요.')
    return expression,target


def validated_rules(entries):
    """Also validate persisted data before it can affect a new classification draft."""
    result = tuple(entries)
    keys = set()
    ids = set()
    for entry in result:
        try:
            expression,target = validate_values(entry.kind,entry.expression,entry.target)
            if (not re.fullmatch('[0-9a-f]{32}',entry.id) or entry.id in ids or
                    type(entry.revision) is not int or entry.revision < 1 or
                    expression != entry.expression or target != entry.target or
                    (entry.kind,expression) in keys):
                raise ValueError()
            datetime.fromisoformat(entry.created_at)
            datetime.fromisoformat(entry.updated_at)
        except (ValueError,TypeError,AttributeError,ShippingError) as exc:
            raise ShippingError('로컬 분류 사전의 내용을 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다. 정상 백업을 확인해 주세요.') from exc
        ids.add(entry.id)
        keys.add((entry.kind,expression))
    return result


def validate_extension(connection):
    # The additional kind has its own optional tables. Older readers still see
    # their original two kinds; opening an existing DB never creates tables.
    _validate_group(connection,DESTINATION_TABLES,'destination_dictionary_meta')
    return _validate_group(connection,TABLES,'classification_dictionary_meta')


def _validate_group(connection,tables,meta):
    found = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    present = found & set(tables)
    if not present:return False
    if present != set(tables):
        raise ShippingError('로컬 분류 사전의 저장 구조를 확인하지 못했습니다. 기존 자료는 초기화하지 않았습니다.')
    if [row[0] for row in connection.execute('SELECT version FROM '+meta)] != [1]:
        raise ShippingError('지원하지 않는 로컬 분류 사전 버전입니다. 기존 자료는 변경하지 않았습니다.')
    for name,columns in tables.items():
        if {row[1] for row in connection.execute('PRAGMA table_info('+name+')')} != columns:
            raise ShippingError('로컬 분류 사전의 저장 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def entries(connection):
    base=validate_extension(connection);result=[]
    for table,present in (('classification_dictionary_entries',base),
            ('destination_dictionary_entries',_validate_group(connection,DESTINATION_TABLES,'destination_dictionary_meta'))):
        if not present:continue
        rows=validated_rules(DictionaryEntry(**dict(row)) for row in connection.execute('SELECT * FROM '+table+' ORDER BY kind,expression,id'))
        if any((e.kind=='destination') != (table=='destination_dictionary_entries') for e in rows):
            raise ShippingError('로컬 분류 사전의 종류를 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다.')
        result.extend(rows)
    return validated_rules(sorted(result,key=lambda e:(e.kind,e.expression,e.id)))


def create_extension(connection,kind='label'):
    if kind=='destination':
        if _validate_group(connection,DESTINATION_TABLES,'destination_dictionary_meta'):return
        connection.execute('CREATE TABLE destination_dictionary_meta (version INTEGER NOT NULL)')
        connection.execute('INSERT INTO destination_dictionary_meta VALUES (1)')
        connection.execute('''CREATE TABLE destination_dictionary_entries (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind='destination'), expression TEXT NOT NULL,
            target TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            UNIQUE(kind,expression))''')
        return
    if validate_extension(connection):return
    connection.execute('CREATE TABLE classification_dictionary_meta (version INTEGER NOT NULL)')
    connection.execute('INSERT INTO classification_dictionary_meta VALUES (1)')
    connection.execute('''CREATE TABLE classification_dictionary_entries (
        id TEXT PRIMARY KEY, kind TEXT NOT NULL, expression TEXT NOT NULL, target TEXT NOT NULL,
        revision INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        UNIQUE(kind,expression))''')


def approve(store,kind,expression,target,*,identifier=None,revision=0):
    expression,target = validate_values(kind,expression,target)
    current = entries(store.connection)
    old = next((e for e in current if e.id == identifier),None)
    if ((identifier is not None and old is None) or
            (old is not None and old.revision != revision) or (identifier is None and revision != 0)):
        raise ShippingError('다른 작업에서 사전이 변경되었습니다. 목록을 다시 열어 확인해 주세요. 입력 내용은 아직 저장하지 않았습니다.')
    if any(e.kind==kind and e.expression==expression and e.id!=identifier for e in current):
        raise ShippingError('같은 종류의 표현이 이미 등록되어 있습니다. 목록에서 해당 표현을 수정해 주세요.')
    present=(_validate_group(store.connection,DESTINATION_TABLES,'destination_dictionary_meta') if kind=='destination' else validate_extension(store.connection))
    if not present:
        recovery = store.path.with_name('before-classification-dictionary-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3')
        store.backup(recovery)
    with store._transaction():
        if kind=='destination':create_extension(store.connection,kind)
        else:create_extension(store.connection)
        table=_table(kind)
        now = timestamp()
        if old is None:
            saved = DictionaryEntry(uuid4().hex,kind,expression,target,1,now,now)
            store.connection.execute('INSERT INTO '+table+' VALUES (?,?,?,?,?,?,?)',
                (saved.id,saved.kind,saved.expression,saved.target,saved.revision,saved.created_at,saved.updated_at))
        else:
            saved = DictionaryEntry(old.id,kind,expression,target,old.revision+1,old.created_at,now)
            if _table(old.kind)!=table:
                result=store.connection.execute('DELETE FROM '+_table(old.kind)+' WHERE id=? AND revision=?',(old.id,revision))
                if result.rowcount!=1:raise ShippingError('사전이 변경되었습니다. 목록을 다시 열어 확인해 주세요.')
                store.connection.execute('INSERT INTO '+table+' VALUES (?,?,?,?,?,?,?)',
                    (saved.id,saved.kind,saved.expression,saved.target,saved.revision,saved.created_at,saved.updated_at))
                return saved
            result = store.connection.execute('UPDATE '+table+''' SET kind=?,expression=?,target=?,
                revision=?,updated_at=? WHERE id=? AND revision=?''',
                (kind,expression,target,saved.revision,now,old.id,old.revision))
            if result.rowcount != 1:raise ShippingError('사전이 변경되었습니다. 목록을 다시 열어 확인해 주세요.')
    return saved


def remove(store,identifier,revision):
    entry=next((e for e in entries(store.connection) if e.id==identifier),None)
    if entry is None:raise ShippingError('삭제할 사전 표현을 찾지 못했습니다. 목록을 다시 열어 주세요.')
    with store._transaction():
        result = store.connection.execute('DELETE FROM '+_table(entry.kind)+' WHERE id=? AND revision=?',(identifier,revision))
        if result.rowcount != 1:raise ShippingError('사전이 변경되었습니다. 목록을 다시 열어 확인해 주세요. 삭제하지 않았습니다.')
