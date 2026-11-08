"""Local intake/review metadata. Original requests and shipping status stay independent."""
from datetime import date, datetime
import json
from .shipping_store import ShippingError, timestamp


TABLES = {
    'request_intake_meta': {'version'},
    'request_intakes': {'shipment_id','received_day','state','reviewed_at','assignments_json'},
}


def validate_extension(connection, *, known_tables=None):
    tables=known_tables if known_tables is not None else {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    found=tables & set(TABLES)
    if not found:return False
    if found!=set(TABLES):raise ShippingError('요청서 접수 구조를 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다.')
    if [r[0] for r in connection.execute('SELECT version FROM request_intake_meta')]!=[1]:
        raise ShippingError('이 요청서 접수 버전은 지원하지 않습니다. 정상 백업을 확인해 주세요.')
    for name,columns in TABLES.items():
        if {r[1] for r in connection.execute('PRAGMA table_info('+name+')')}!=columns:
            raise ShippingError('요청서 접수 구조를 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다.')
    return True


def create_extension(connection):
    if validate_extension(connection):return
    for sql in (
        'CREATE TABLE request_intake_meta (version INTEGER NOT NULL)',
        'INSERT INTO request_intake_meta VALUES (1)',
        """CREATE TABLE request_intakes (shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),
        received_day TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('unreviewed','reviewed')),
        reviewed_at TEXT NOT NULL,assignments_json TEXT NOT NULL)""",
        'CREATE INDEX intake_received_day ON request_intakes(received_day)',
        'CREATE INDEX intake_review_state ON request_intakes(state)',
    ):connection.execute(sql)


def decode(row):
    try:
        result=dict(row)
        if date.fromisoformat(result['received_day']).isoformat()!=result['received_day']:raise ValueError()
        if result['state'] not in ('unreviewed','reviewed'):raise ValueError()
        if result['state']=='reviewed':datetime.fromisoformat(result['reviewed_at'])
        elif result['reviewed_at']:raise ValueError()
        if not isinstance(json.loads(result['assignments_json']),list):raise ValueError()
        return result
    except (ValueError,TypeError,KeyError):
        raise ShippingError('요청서 검토 상태를 확인하지 못했습니다. 기존 자료는 보존했습니다.') from None


def read(connection,identifier):
    if not validate_extension(connection):return None
    row=connection.execute('SELECT * FROM request_intakes WHERE shipment_id=?',(identifier,)).fetchone()
    return decode(row) if row else None


def append(connection,record):
    create_extension(connection)
    connection.execute('INSERT INTO request_intakes VALUES (?,?,?,?,?)',
        (record.id,datetime.fromisoformat(record.created_at).date().isoformat(),'unreviewed','','[]'))


def mark_reviewed(connection,record,assignments):
    if read(connection,record.id) is None:raise ShippingError('자동 접수한 요청서만 검토 완료로 표시할 수 있습니다.')
    connection.execute('UPDATE request_intakes SET state=?,reviewed_at=?,assignments_json=? WHERE shipment_id=?',
        ('reviewed',timestamp(),json.dumps(assignments,ensure_ascii=False),record.id))


def projection(connection, *, known_tables=None):
    if not validate_extension(connection,known_tables=known_tables):return '',",'' AS intake_state,'' AS received_day"
    return (' LEFT JOIN request_intakes intake ON intake.shipment_id=s.id',
            ",COALESCE(intake.state,'') AS intake_state,COALESCE(intake.received_day,'') AS received_day")


def restore_classification(evidence,record):
    """Review shows the saved extraction, even after the user's dictionary changes."""
    from .classification_contracts import Classification,Candidate
    from .request_dictionary import DictionaryEntry,validated_rules
    try:
        candidates={key:[Candidate(**{**item,'words':tuple(item['words']),
            'dictionary_ids':tuple(item.get('dictionary_ids',()))}) for item in values]
            for key,values in evidence['candidates'].items()}
        warnings=evidence['warnings']
        if not isinstance(warnings,list) or not all(isinstance(s,str) for s in warnings):raise ValueError()
        dictionary=validated_rules(tuple(DictionaryEntry(**entry) for entry in evidence.get('dictionary',[])))
        scope=evidence.get('row_scope')
        if scope is not None:
            if (not isinstance(scope,dict) or not isinstance(scope.get('source_id'),str) or
                    any(type(scope.get(k)) is not int for k in ('page','row','row_count')) or
                    scope['page']<0 or not 1<=scope['row']<=scope['row_count'] or
                    any(not isinstance(scope.get(k),list) or not scope[k] or any(type(i) is not int or i<0 for i in scope[k]) for k in ('quantity_words','table_words'))):raise ValueError()
        from .date_contracts import read_estimates,read_provenance
        return Classification(record,candidates,warnings,dictionary,row_scope=scope,
            year_estimates=read_estimates(evidence.get('year_estimates',{})),
            date_provenance=read_provenance(evidence.get('date_provenance',{})))
    except (ValueError,TypeError,KeyError,AttributeError):
        raise ShippingError('등록 당시 분류 정보를 확인하지 못했습니다. 원본은 변경하지 않았습니다.') from None
