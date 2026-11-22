"""DB12 sales profile, immutable complete revisions and soft source references."""
from ..shipping_store import ShippingError
from .common import unpack,validate

TABLES={
'sales_meta':{'version'},
'sales_records':{'id','source_shipment','revision','operation_id','state','day','company_id','customer_id','created_at','search_text'},
'sales_revisions':{'sale_id','revision','at','action','operation_id','payload_json'},
'sales_source_links':{'sale_id','revision','snapshot_json'},
'sales_events':{'id','sale_id','revision','at','action','payload_json'},
}
TABLE_ORDER=tuple(TABLES)


def validate_schema(c,*,required=False):
    found={r[0]for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}&TABLES.keys()
    if not found and not required:return False
    if not required or found!=TABLES.keys()or [r[0]for r in c.execute('SELECT version FROM sales_meta')]!=[1]:raise ShippingError('판매 자료의 형식을 확인하지 못했습니다. 기존 자료는 유지합니다.')
    for t,fields in TABLES.items():
        if {r[1]for r in c.execute('PRAGMA table_info('+t+')')}!=fields:raise ShippingError('판매 자료 구조가 올바르지 않습니다.')
    triggers={t+'_'+op for t in ('sales_revisions','sales_events')for op in ('update','delete')}
    if not triggers<={r[0]for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}:raise ShippingError('판매 이력 보존 장치를 확인하지 못했습니다.')
    for t,expected in [('sales_revisions',{('sale_id','sales_records','id')}),('sales_source_links',{('sale_id','sales_records','id')}),('sales_events',{('sale_id','sales_revisions','sale_id'),('revision','sales_revisions','revision')})]:
        if {(r[3],r[2],r[4])for r in c.execute('PRAGMA foreign_key_list('+t+')')}!=expected:raise ShippingError('판매 이력의 소유 관계가 올바르지 않습니다.')
    for table,columns in [('sales_records',('source_shipment',)),('sales_revisions',('operation_id',))]:
        unique={tuple(r[0]for r in c.execute('SELECT name FROM pragma_index_info(?)',(row[0],)))for row in c.execute('SELECT name FROM pragma_index_list(?) WHERE "unique"=1',(table,))}
        if columns not in unique:raise ShippingError('판매 중복 방지 장치를 확인하지 못했습니다.')
    if c.execute('SELECT 1 FROM sales_records h LEFT JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision LEFT JOIN sales_source_links l ON l.sale_id=h.id WHERE r.sale_id IS NULL OR l.revision IS NOT h.revision OR r.operation_id IS NOT h.operation_id LIMIT 1').fetchone():raise ShippingError('판매 기록과 이력의 연결이 올바르지 않습니다.')
    return True


def create_schema(c):
    if {r[0]for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}&TABLES.keys():validate_schema(c,required=True);return
    statements=(
    'CREATE TABLE sales_meta(version INTEGER NOT NULL)','INSERT INTO sales_meta VALUES(1)',
    "CREATE TABLE sales_records(id TEXT PRIMARY KEY,source_shipment TEXT NOT NULL UNIQUE,revision INTEGER NOT NULL CHECK(revision>0),operation_id TEXT NOT NULL UNIQUE,state TEXT NOT NULL CHECK(state IN ('draft','confirmed','cancelled')),day TEXT NOT NULL,company_id TEXT NOT NULL,customer_id TEXT NOT NULL,created_at TEXT NOT NULL,search_text TEXT NOT NULL)",
    'CREATE TABLE sales_revisions(sale_id TEXT NOT NULL REFERENCES sales_records(id),revision INTEGER NOT NULL CHECK(revision>0),at TEXT NOT NULL,action TEXT NOT NULL,operation_id TEXT NOT NULL UNIQUE,payload_json TEXT NOT NULL,PRIMARY KEY(sale_id,revision))',
    'CREATE TABLE sales_source_links(sale_id TEXT PRIMARY KEY REFERENCES sales_records(id),revision INTEGER NOT NULL,snapshot_json TEXT NOT NULL)',
    'CREATE TABLE sales_events(id INTEGER PRIMARY KEY,sale_id TEXT NOT NULL,revision INTEGER NOT NULL,at TEXT NOT NULL,action TEXT NOT NULL,payload_json TEXT NOT NULL,FOREIGN KEY(sale_id,revision)REFERENCES sales_revisions(sale_id,revision))',
    'CREATE INDEX sales_day ON sales_records(day,state,created_at)',
    'CREATE INDEX sales_company ON sales_records(company_id,day)',
    'CREATE INDEX sales_customer ON sales_records(customer_id,day)',
    )
    for sql in statements:c.execute(sql)
    for t in ('sales_revisions','sales_events'):
        for op in ('update','delete'):c.execute('CREATE TRIGGER '+t+'_'+op+' BEFORE '+op.upper()+' ON '+t+" BEGIN SELECT RAISE(ABORT,'sales history immutable'); END")


def validate_data(c,*,stop=None):
    if not validate_schema(c,required=c.execute('PRAGMA user_version').fetchone()[0]>=12):return
    for row in c.execute('SELECT * FROM sales_revisions ORDER BY sale_id,revision'):
        if stop:stop()
        validate(unpack(row['payload_json']))
    for row in c.execute('SELECT h.*,r.payload_json,l.snapshot_json FROM sales_records h JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision JOIN sales_source_links l ON l.sale_id=h.id'):
        if stop:stop()
        v=unpack(row['payload_json']);validate(v)
        if (v['source_id']!=row['source_shipment']or v['state']!=row['state']or v['day']!=row['day']or v['parties']['company_id']!=row['company_id']or v['parties']['customer_id']!=row['customer_id']or unpack(row['snapshot_json'])!=v['basis']):raise ShippingError('판매 최신 기록과 근거가 다릅니다.')
        count=c.execute('SELECT count(*),min(revision),max(revision) FROM sales_revisions WHERE sale_id=?',(row['id'],)).fetchone()
        if tuple(count)!=(row['revision'],1,row['revision']):raise ShippingError('판매 변경 이력이 누락되었습니다.')
    if c.execute('SELECT 1 FROM sales_revisions r LEFT JOIN sales_events e ON e.sale_id=r.sale_id AND e.revision=r.revision GROUP BY r.sale_id,r.revision HAVING count(e.id)!=1 LIMIT 1').fetchone():raise ShippingError('판매 조작 이력이 누락되거나 중복되었습니다.')
    for row in c.execute('SELECT e.*,r.at AS revision_at,r.action AS revision_action,r.payload_json AS revision_payload FROM sales_events e JOIN sales_revisions r ON r.sale_id=e.sale_id AND r.revision=e.revision'):
        if stop:stop()
        event=unpack(row['payload_json']);v=unpack(row['revision_payload'])
        if row['at']!=row['revision_at']or row['action']!=row['revision_action']or event!=dict(reason=v['reason'],source_id=v['source_id']):raise ShippingError('판매 조작 이력과 당시 값이 다릅니다.')


def upgrade(c):
    if c.execute('PRAGMA user_version').fetchone()[0]!=11:return
    create_schema(c);c.execute('PRAGMA user_version=12')
