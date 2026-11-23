"""DB13 movement ledger; independent of legacy accounts and balances."""
from ..shipping_store import ShippingError
from ..pallets.common import unpack, text, day, number, reason, operation

TABLES = {
    'kpp_movement_meta': {'version'},
    'kpp_movement_records': {'id','revision','day','kind','company_id','customer_id','place_id','state','created_at','updated_at','search_text'},
    'kpp_movement_revisions': {'movement_id','revision','at','action','operation_id','payload_json'},
}
TABLE_ORDER = tuple(TABLES)
FIELDS = ('day','kind','company_id','customer_id','place_id','pallet_kind','size','quantity','memo')


def validate_value(v):
    if not isinstance(v,dict) or set(v)!=set(FIELDS):raise ShippingError('출납 입력 내용을 확인해 주세요.')
    for key in FIELDS:text(v[key])
    if day(v['day'])!=v['day'] or v['kind'] not in ('out','return'):raise ShippingError('출납 날짜와 출고·회수 구분을 확인해 주세요.')
    for key in ('company_id','customer_id','place_id','pallet_kind','size'):
        if not v[key].strip():raise ShippingError('우리 업체·거래처·납품 장소·파레트 종류·규격을 모두 선택하거나 입력해 주세요.')
    number(v['quantity'])


def validate_payload(p):
    if not isinstance(p,dict) or set(p)!={'value','parties','state','reason','expected_revision','target'}:raise ShippingError('출납 이력의 내용을 확인하지 못했습니다.')
    validate_value(p['value']);s=p['parties']
    from ..pallets.common import identity
    if not isinstance(s,dict):raise ShippingError('출납 당시 연결 근거가 없습니다.')
    try:
        identity(s)
        for key in ('company_id','customer_id','place_id','company_name','customer_name','place_name','company_business','customer_business','place_address'):
            raw=text(s[key])
            if key not in ('company_business','customer_business') and not raw.strip():raise ShippingError('출납 당시 이름·연결 근거를 확인하지 못했습니다.')
        if any(s[k]!=p['value'][k] for k in ('company_id','customer_id','place_id')):raise ShippingError('출납 당시 연결이 입력과 다릅니다.')
    except (KeyError,TypeError) as exc:raise ShippingError('출납 당시 연결 근거를 확인하지 못했습니다.') from exc
    if p['state'] not in ('active','cancelled') or type(p['expected_revision']) is not int or p['expected_revision']<0:raise ShippingError('출납 이력 상태가 올바르지 않습니다.')
    text(p['target']);text(p['reason'])
    if p['expected_revision']:reason(p['reason'])


def search_text(p):
    return ' '.join((*(p['value'][k] for k in FIELDS),p['parties']['company_name'],p['parties']['customer_name'],p['parties']['place_name'],p['parties']['place_address'])).casefold()


def create_schema(c):
    if {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}&TABLES.keys():validate_schema(c,required=True);return
    for sql in (
        'CREATE TABLE kpp_movement_meta(version INTEGER NOT NULL)', 'INSERT INTO kpp_movement_meta VALUES(1)',
        "CREATE TABLE kpp_movement_records(id TEXT PRIMARY KEY,revision INTEGER NOT NULL CHECK(revision>0),day TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('out','return')),company_id TEXT NOT NULL,customer_id TEXT NOT NULL,place_id TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('active','cancelled')),created_at TEXT NOT NULL,updated_at TEXT NOT NULL,search_text TEXT NOT NULL)",
        'CREATE TABLE kpp_movement_revisions(movement_id TEXT NOT NULL REFERENCES kpp_movement_records(id),revision INTEGER NOT NULL CHECK(revision>0),at TEXT NOT NULL,action TEXT NOT NULL,operation_id TEXT NOT NULL UNIQUE,payload_json TEXT NOT NULL,PRIMARY KEY(movement_id,revision))',
        'CREATE INDEX kpp_movement_day ON kpp_movement_records(day,created_at,id)',
        'CREATE INDEX kpp_movement_company ON kpp_movement_records(company_id,day)',
        'CREATE INDEX kpp_movement_scope ON kpp_movement_records(company_id,customer_id,place_id,kind,state,day)',
    ):c.execute(sql)
    for op in ('update','delete'):
        c.execute('CREATE TRIGGER kpp_movement_revisions_'+op+' BEFORE '+op.upper()+" ON kpp_movement_revisions BEGIN SELECT RAISE(ABORT,'KPP movement history immutable'); END")


def validate_schema(c,*,required=False):
    found={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}&TABLES.keys()
    if not found and not required:return False
    if not required or found!=TABLES.keys() or [r[0] for r in c.execute('SELECT version FROM kpp_movement_meta')]!=[1]:raise ShippingError('KPP 출납 저장 형식을 확인하지 못했습니다.')
    for t,cols in TABLES.items():
        if {r[1] for r in c.execute('PRAGMA table_info('+t+')')}!=cols:raise ShippingError('KPP 출납 저장 구조가 올바르지 않습니다.')
    if not {'kpp_movement_revisions_update','kpp_movement_revisions_delete'}<={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}:raise ShippingError('KPP 출납 이력 보존 장치가 없습니다.')
    if {(r[3],r[2],r[4]) for r in c.execute('PRAGMA foreign_key_list(kpp_movement_revisions)')}!={('movement_id','kpp_movement_records','id')}:raise ShippingError('KPP 출납 이력 소유 관계가 올바르지 않습니다.')
    unique={tuple(r[0] for r in c.execute('SELECT name FROM pragma_index_info(?)',(row[0],))) for row in c.execute('SELECT name FROM pragma_index_list(?) WHERE "unique"=1',('kpp_movement_revisions',))}
    if ('operation_id',) not in unique or ('movement_id','revision') not in unique:raise ShippingError('KPP 출납 중복 방지 장치가 없습니다.')
    if c.execute('SELECT 1 FROM kpp_movement_records h LEFT JOIN kpp_movement_revisions r ON r.movement_id=h.id AND r.revision=h.revision WHERE r.movement_id IS NULL LIMIT 1').fetchone():raise ShippingError('KPP 출납 최신 이력이 없습니다.')
    return True


def validate_data(c,*,stop=None):
    if not validate_schema(c,required=c.execute('PRAGMA user_version').fetchone()[0]>=13):return
    for h in c.execute('SELECT * FROM kpp_movement_records'):
        previous=None;count=0;first_at=None
        for r in c.execute('SELECT * FROM kpp_movement_revisions WHERE movement_id=? ORDER BY revision',(h['id'],)):
            if stop:stop()
            count+=1;p=unpack(r['payload_json']);validate_payload(p);operation(r['operation_id'])
            expected_action='register' if count==1 else 'cancel' if p['state']=='cancelled' else 'correct'
            if r['revision']!=count or p['expected_revision']!=count-1 or p['target']!=(h['id'] if count>1 else '') or r['action']!=expected_action or previous and previous['state']=='cancelled' or count==1 and p['state']!='active':raise ShippingError('KPP 출납 변경 이력이 누락되거나 올바르지 않습니다.')
            if count==1:first_at=r['at']
            if r['action']=='cancel' and (p['value']!=previous['value'] or p['parties']!=previous['parties']):raise ShippingError('KPP 출납 취소 전 내용이 다릅니다.')
            previous=p
        if count!=h['revision'] or h['created_at']!=first_at or h['updated_at']!=r['at'] or any(h[k]!=previous['value'][k] for k in ('day','kind','company_id','customer_id','place_id')) or h['state']!=previous['state'] or h['search_text']!=search_text(previous):raise ShippingError('KPP 출납 최신 값과 이력이 다릅니다.')
    if c.execute('PRAGMA foreign_key_check').fetchone():raise ShippingError('KPP 출납 이력 연결이 손상되었습니다.')


def upgrade(c):
    if c.execute('PRAGMA user_version').fetchone()[0]==12:
        create_schema(c);c.execute('PRAGMA user_version=13')
