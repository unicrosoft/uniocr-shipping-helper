"""Advisory dispatch preparation times and independent local overrides. No automatic closure."""
from dataclasses import dataclass,asdict
from datetime import date,datetime,timedelta
import json
from uuid import uuid4
from .shipping_store import ShippingError,timestamp
from .visit_shipping import is_visit


TABLES={
    'dispatch_plan_meta':{'version'},
    'dispatch_plans':{'shipment_id','day','clock','loading_date','loading_time','revision','created_at','updated_at'},
    'dispatch_plan_history':{'id','shipment_id','at','before_json','after_json'},
}


@dataclass(frozen=True)
class Suggestion:
    day: str = ''
    clock: str = ''
    reason: str = ''


@dataclass(frozen=True)
class DispatchPlan:
    shipment_id: str
    day: str
    clock: str
    loading_date: str
    loading_time: str
    revision: int
    created_at: str
    updated_at: str


def valid_day(value):
    try:return isinstance(value,str) and date.fromisoformat(value).isoformat()==value
    except ValueError:return False


def valid_clock(value):
    try:return isinstance(value,str) and datetime.strptime(value,'%H:%M').strftime('%H:%M')==value
    except ValueError:return False


def suggest(record):
    from .visit_shipping import is_visit
    if is_visit(record):return Suggestion(reason='방문출고는 배차 접수가 필요하지 않습니다. 이전 지정 시각과 이력은 보존합니다.')
    if record.status!='active':return Suggestion(reason='완료·취소 출고는 새 권장 시각을 제안하지 않습니다. 지정한 시각과 이력은 보존합니다.')
    if not valid_day(record.loading_date) or not valid_clock(record.loading_time):
        return Suggestion(reason='상차일과 정확한 상차시간을 확인해 주세요. 미정인 시각은 추정하지 않습니다.')
    if record.loading_time>='12:00':return Suggestion(reason='오후 상차의 권장 기준은 정하지 않았습니다. 필요한 예정 시각을 직접 지정하세요.')
    try:day=(date.fromisoformat(record.loading_date)-timedelta(days=1)).isoformat()
    except OverflowError:return Suggestion(reason='상차 전날을 계산할 수 없습니다. 예정 시각을 직접 지정해 주세요.')
    return Suggestion(day,'16:00','오전 상차의 전날 16:00경 준비 권장 · 마감시각이 아닙니다. 주말·공휴일을 임의로 옮기지 않습니다.')


def needs_review(record,plan):
    from .visit_shipping import is_visit
    if is_visit(record):return False
    return bool(plan and plan.day and (plan.loading_date,plan.loading_time)!=(record.loading_date,record.loading_time))


def summary(record,plan):
    from .visit_shipping import is_visit
    if is_visit(record):return '방문출고 · 배차 접수 해당 없음'+('\n이전 배차 예정 기록은 보존되어 있습니다.' if plan and plan.day else '')
    recommendation=suggest(record)
    lines=['권장: '+(recommendation.day+' '+recommendation.clock+'경' if recommendation.day else '제안 없음 · 상차 일정/상태 확인')]
    if plan and plan.day:lines.append('직접 지정: '+plan.day+' '+(plan.clock or '시간 미정'))
    else:lines.append('준비 안내 · 자동 마감/업무 완료 없음')
    if needs_review(record,plan):lines.append('상차 일정 변경 · 지정 시각을 다시 확인해 주세요.')
    return '\n'.join(lines)


def validate_extension(connection, *, known_tables=None):
    found=known_tables if known_tables is not None else {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    present=found & set(TABLES)
    if not present:return False
    if present!=set(TABLES):raise ShippingError('배차 예정 시각의 저장 구조를 확인하지 못했습니다. 기존 자료는 초기화하지 않았습니다.')
    if [row[0] for row in connection.execute('SELECT version FROM dispatch_plan_meta')]!=[1]:
        raise ShippingError('지원하지 않는 배차 예정 시각 버전입니다. 기존 자료는 변경하지 않았습니다.')
    for name,columns in TABLES.items():
        if {row[1] for row in connection.execute('PRAGMA table_info('+name+')')}!=columns:
            raise ShippingError('배차 예정 시각의 저장 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def create_extension(connection):
    if validate_extension(connection):return
    connection.execute('CREATE TABLE dispatch_plan_meta (version INTEGER NOT NULL)')
    connection.execute('INSERT INTO dispatch_plan_meta VALUES (1)')
    connection.execute('''CREATE TABLE dispatch_plans (shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),
        day TEXT NOT NULL,clock TEXT NOT NULL,loading_date TEXT NOT NULL,loading_time TEXT NOT NULL,
        revision INTEGER NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)''')
    connection.execute('''CREATE TABLE dispatch_plan_history (id INTEGER PRIMARY KEY,
        shipment_id TEXT NOT NULL REFERENCES shipments(id),at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL)''')
    connection.execute('CREATE INDEX dispatch_plan_history_shipment ON dispatch_plan_history(shipment_id,id)')


def validate_values(day,clock):
    if not isinstance(day,str) or not isinstance(clock,str) or (day and not valid_day(day)) or (clock and (not day or not valid_clock(clock))):
        raise ShippingError('배차 요청 예정일과 시각을 확인해 주세요. 시각은 날짜와 함께 지정합니다.')


def load(connection,identifier):
    if not validate_extension(connection):return None
    row=connection.execute('SELECT * FROM dispatch_plans WHERE shipment_id=?',(identifier,)).fetchone()
    if row is None:return None
    return decode_plan(dict(row))


def decode_plan(row):
    """Shared row validation for single-plan reads and batched calendar projections."""
    try:
        plan=DispatchPlan(**row)
        validate_values(plan.day,plan.clock)
        validate_values(plan.loading_date,plan.loading_time)
        if type(plan.revision) is not int or plan.revision<1:raise ValueError()
        datetime.fromisoformat(plan.created_at);datetime.fromisoformat(plan.updated_at)
        return plan
    except (ValueError,TypeError,ShippingError) as exc:
        raise ShippingError('저장된 배차 예정 시각을 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다. 정상 백업을 확인해 주세요.') from exc


def save(store,identifier,day,clock,*,revision,shipment_version):
    validate_values(day,clock)
    current=store.get(identifier)
    if is_visit(current):raise ShippingError('방문출고는 배차 요청 예정이 필요하지 않습니다. 이전 배차 기록은 보존합니다.')
    validate_values(current.loading_date,current.loading_time)
    old=load(store.connection,identifier)
    if (old.revision if old else 0)!=revision or current.version!=shipment_version:
        raise ShippingError('다른 작업에서 출고 또는 배차 예정이 변경되었습니다. 창을 다시 열어 확인해 주세요. 입력은 아직 저장하지 않았습니다.')
    if old is None and not day:return None
    if old and (day,clock,current.loading_date,current.loading_time)==(old.day,old.clock,old.loading_date,old.loading_time):return old
    if not validate_extension(store.connection):
        recovery=store.path.with_name('before-dispatch-plan-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3')
        store.backup(recovery)
    with store._transaction():
        from .shipping_trash import assert_visible
        assert_visible(store.connection,identifier)
        latest=store.get(identifier)
        latest_plan=load(store.connection,identifier)
        if (latest.version!=shipment_version or (latest_plan.revision if latest_plan else 0)!=revision or
                (latest.loading_date,latest.loading_time)!=(current.loading_date,current.loading_time)):
            raise ShippingError('배차 예정이 변경되었습니다. 창을 다시 열어 확인해 주세요. 기존 내용은 유지합니다.')
        create_extension(store.connection)
        now=timestamp()
        saved=DispatchPlan(identifier,day,clock,current.loading_date,current.loading_time,revision+1,old.created_at if old else now,now)
        if old:
            store.connection.execute('''UPDATE dispatch_plans SET day=?,clock=?,loading_date=?,loading_time=?,
                revision=?,updated_at=? WHERE shipment_id=?''',(day,clock,saved.loading_date,saved.loading_time,saved.revision,now,identifier))
        else:
            store.connection.execute('INSERT INTO dispatch_plans VALUES (?,?,?,?,?,?,?,?)',
                (identifier,day,clock,saved.loading_date,saved.loading_time,saved.revision,now,now))
        store.connection.execute('INSERT INTO dispatch_plan_history(shipment_id,at,before_json,after_json) VALUES (?,?,?,?)',
            (identifier,now,json.dumps(asdict(old),ensure_ascii=False) if old else '',json.dumps(asdict(saved),ensure_ascii=False)))
    return saved


def history(connection,identifier):
    if not validate_extension(connection):return []
    return [dict(row) for row in connection.execute('SELECT * FROM dispatch_plan_history WHERE shipment_id=? ORDER BY id DESC',(identifier,))]


def history_text(entries):
    try:
        lines=[]
        for entry in entries:
            before=json.loads(entry['before_json']) if entry['before_json'] else {}
            after=json.loads(entry['after_json'])
            def caption(value):
                return value['day']+' '+(value['clock'] or '시간 미정') if value.get('day') else '직접 지정 없음 · 권장만 표시'
            lines.extend([entry['at']+'  배차 요청 예정 변경',caption(before)+' → '+caption(after),
                          '확인 당시 상차: '+(after['loading_date'] or '미정')+' '+after['loading_time'],''])
        return '\n'.join(lines)
    except (ValueError,KeyError,TypeError,AttributeError) as exc:
        raise ShippingError('배차 예정 변경 이력을 표시하지 못했습니다. 기존 자료는 유지합니다. 정상 백업을 확인해 주세요.') from exc
