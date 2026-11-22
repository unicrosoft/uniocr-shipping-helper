"""One repository-owned sales lifecycle per shipment; explicit user operations."""
from copy import deepcopy
from dataclasses import asdict
import sqlite3
from uuid import uuid4
from functools import wraps
from ..shipping_store import ShippingError,timestamp,database_read
from ..shipping_trash import assert_visible,visible_clause
from ..reference_data import company_label
from ..shipment_calculation import exact_sum
from .common import candidate as make_candidate,source as validate_source,validate,issues,amounts,fingerprint,line_keys,pack,unpack,text,day
from .schema import upgrade


def source_snapshot(method):
    """Keep a multi-query source capture at one read point; borrow outer writes."""
    @wraps(method)
    def read(self,*args,**kwargs):
        c=self.c;owned=not c.in_transaction
        if owned:c.execute('BEGIN')
        try:return method(self,*args,**kwargs)
        finally:
            if owned:c.rollback()
    return read


class SalesStore:
    def __init__(self,owner):self.owner=owner
    @property
    def connection(self):return self.owner.connection
    @property
    def c(self):
        if self.owner.connection is None:raise ShippingError('판매 자료가 닫혀 있습니다. 다시 열어 주세요.')
        return self.owner.connection

    def _master(self,kind,identifier):
        if not identifier:return None
        try:return self.owner.references.get(kind,identifier)
        except ShippingError:return None

    @database_read
    @source_snapshot
    def capture(self,identifier):
        assert_visible(self.c,identifier);r=self.owner.get(identifier);ref=r.reference or{}
        company=self._master('companies',ref.get('company_id'));customer=self._master('customers',ref.get('customer_id'))
        p=dict(company_id=ref.get('company_id')or'',customer_id=ref.get('customer_id')or'',place_id=ref.get('place_id')or'',
            company_name=ref.get('company_name')or company_label(r),customer_name=r.customer,place_name=ref.get('place_name')or'',place_address=ref.get('place_address')or r.unloading_place,
            company_business=(company or{}).get('business_key',''),customer_business=(customer or{}).get('business_key',''),
            company_state=(company or{}).get('state','missing'),customer_state=(customer or{}).get('state','missing'),company_active=bool((company or{}).get('active')),customer_active=bool((customer or{}).get('active')))
        docs=[]if not self.owner.has_request(identifier)else[dict(row)for row in self.c.execute('SELECT s.id,s.name,s.sha256 FROM request_sources s JOIN request_bundles b ON b.id=s.bundle_id WHERE b.shipment_id=? ORDER BY s.position,s.id',(identifier,))]
        value=dict(id=r.id,version=r.version,parties=p,status=r.status,dates={k:getattr(r,k)for k in ('loading_date','unloading_date','visit_date')},loading_place=r.loading_place,unloading_place=r.unloading_place,items=[asdict(i)for i in r.items],calculation=deepcopy(r.calculation),documents=docs)
        try:validate_source(value)
        except (KeyError,ValueError,TypeError):raise ShippingError('원출고의 판매 연결 근거를 확인하지 못했습니다.') from None
        return value

    @database_read
    def candidate(self,identifier):return make_candidate(self.capture(identifier))

    @database_read
    def get(self,identifier):
        row=self.c.execute('SELECT h.*,r.payload_json,l.snapshot_json FROM sales_records h JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision JOIN sales_source_links l ON l.sale_id=h.id WHERE h.id=?',(identifier,)).fetchone()
        if row is None:raise ShippingError('판매 기록을 찾지 못했습니다.')
        v=unpack(row['payload_json']);validate(v)
        if v['state']!=row['state']or v['source_id']!=row['source_shipment']or v['day']!=row['day']or v['parties']['company_id']!=row['company_id']or v['parties']['customer_id']!=row['customer_id']or unpack(row['snapshot_json'])!=v['basis']:raise ShippingError('판매 기록의 현재 값과 보관 근거가 다릅니다.')
        return dict(id=row['id'],revision=row['revision'],created_at=row['created_at'],value=v)

    @database_read
    def linked(self,source_id):
        row=self.c.execute('SELECT id FROM sales_records WHERE source_shipment=?',(source_id,)).fetchone()
        return self.get(row[0])if row else None

    def health(self,value):
        try:
            fresh=self.capture(value['source_id'])
            if fingerprint(fresh)!=fingerprint(value['basis']):return '원출고 변경 · 재확인 필요'
        except ShippingError:return '복원·삭제 등으로 연결 확인 필요 · 당시 값 보존'
        return ''

    def recheck(self,value):
        v=deepcopy(value);validate(v,edited=True);fresh=self.capture(v['source_id'])
        if line_keys(fresh)!=[l['key']for l in v['lines']]or any(fresh['parties'][k]!=v['parties'][k]for k in ('company_id','customer_id')):
            raise ShippingError('업체·거래처 또는 품목 구성이 바뀌었습니다. 현재 출고 후보와 비교해 다시 불러와 주세요. 입력은 유지합니다.')
        v['basis']=fresh;v['checked_basis']=fingerprint(fresh);return v

    def confirmation_issues(self,value,previous=None):
        result=issues(value)
        is_new=previous is None or not previous['first_confirmed_at']or previous['state']=='cancelled'or previous['reactivation']
        if is_new:
            try:
                fresh=self.capture(value['source_id']);p=fresh['parties']
                if not all(p[k+'_active']and p[k+'_state']=='ready'for k in ('company','customer')):result.append('사용 중인 정식 우리 업체·거래처만 새 판매 확정에 사용할 수 있습니다.')
                if fingerprint(fresh)!=fingerprint(value['basis']):result.append('원출고가 변경되었습니다. 현재 자료를 직접 대조하거나 후보를 다시 불러와 주세요.')
            except ShippingError as exc:result.append(str(exc))
        if value['reactivation']and value['checked_basis']!=fingerprint(value['basis']):result.append('취소 후 재확정은 현재 출고 대조를 직접 완료해야 합니다.')
        return result

    def _write(self,identifier,revision,created,value,action,operation_id,at):
        p=value['parties'];values=(value['source_id'],revision,operation_id,value['state'],value['day'],p['company_id'],p['customer_id'])
        search=' '.join([p['customer_name'],p['place_name'],p['place_address'],*[l['name']+' '+l['specification']for l in value['lines']]]).casefold()
        if revision==1:self.c.execute('INSERT INTO sales_records VALUES(?,?,?,?,?,?,?,?,?,?)',(identifier,*values,created,search))
        else:self.c.execute('UPDATE sales_records SET source_shipment=?,revision=?,operation_id=?,state=?,day=?,company_id=?,customer_id=?,search_text=? WHERE id=?',(*values,search,identifier))
        self.c.execute('INSERT INTO sales_revisions VALUES(?,?,?,?,?,?)',(identifier,revision,at,action,operation_id,pack(value)))
        self.c.execute('INSERT INTO sales_source_links VALUES(?,?,?) ON CONFLICT(sale_id)DO UPDATE SET revision=excluded.revision,snapshot_json=excluded.snapshot_json',(identifier,revision,pack(value['basis'])))
        self.c.execute('INSERT INTO sales_events(sale_id,revision,at,action,payload_json)VALUES(?,?,?,?,?)',(identifier,revision,at,action,pack(dict(reason=value['reason'],source_id=value['source_id']))))

    def save(self,value,*,identifier=None,revision=0,confirm=False,why='',reopen=False,operation_id=None):
        v=deepcopy(value);validate(v,edited=True);text(why)
        if type(confirm)is not bool or type(reopen)is not bool or type(revision)is not int:raise ShippingError('판매 저장 요청을 확인하지 못했습니다.')
        operation_id=operation_id or uuid4().hex
        if not isinstance(operation_id,str)or len(operation_id)!=32 or any(c not in '0123456789abcdef'for c in operation_id):raise ShippingError('판매 저장 작업 정보를 확인하지 못했습니다.')
        try:
            with self.owner._transaction():
                old=self.get(identifier)if identifier else None;before=old['value']if old else None
                if old and old['revision']!=revision:raise ShippingError('다른 창에서 판매 기록이 변경되었습니다. 입력을 유지하고 최신 기록을 확인해 주세요.')
                if old and before['source_id']!=v['source_id']:raise ShippingError('다른 출고로 판매 연결을 바꿀 수 없습니다. 현재 입력은 유지합니다.')
                if not old and self.linked(v['source_id']):raise ShippingError('이미 판매 이력이 있는 출고입니다. 기존 기록에서 검수·정정해 주세요.')
                if self.c.execute('SELECT 1 FROM sales_revisions WHERE operation_id=?',(operation_id,)).fetchone():raise ShippingError('이미 처리한 저장 요청입니다. 기록을 새로 확인해 주세요.')
                if old and before['first_confirmed_at']and not why.strip():raise ShippingError('정정·취소 후 재검수 사유를 입력해 주세요. 이전 이력은 보존합니다.')
                if old and before['state']=='confirmed'and not confirm:raise ShippingError('확정 기록은 사유를 남겨 정정 확정해야 합니다.')
                if old and before['state']=='cancelled'and not reopen:raise ShippingError('취소된 기록입니다. 같은 기록에서 다시 검수를 직접 선택해 주세요.')
                if reopen and(not old or before['state']!='cancelled'):raise ShippingError('현재 취소된 판매 기록에서만 다시 검수할 수 있습니다.')
                v['state']='draft';v['reason']=why;v['confirmed_at']=before['confirmed_at']if before else'';v['first_confirmed_at']=before['first_confirmed_at']if before else''
                v['reactivation']=bool(reopen or before and before['reactivation'])
                for l in v['lines']:
                    try:a=amounts(l);l.update(calculated=a['calculated'],final=a['final'])
                    except ShippingError:l.update(calculated='',final='')
                if old and before['first_confirmed_at']and v['first_confirmed_at']!=before['first_confirmed_at']:raise ShippingError('최초 판매 확인 기록을 변경할 수 없습니다.')
                parties_changed=not before or v['parties']!=before['parties']
                if parties_changed and v['parties']!=v['basis']['parties']:raise ShippingError('업체·거래처의 선택 근거가 다릅니다. 원래 출고 후보를 다시 확인해 주세요.')
                changed=not before or fingerprint(v['basis'])!=fingerprint(before['basis'])or parties_changed
                if changed:
                    if fingerprint(self.capture(v['source_id']))!=fingerprint(v['basis']):raise ShippingError('선택한 원출고 근거가 변경되었습니다. 입력을 유지하고 다시 대조해 주세요.')
                at=timestamp();action='다시 검수'if reopen else'검수 사본 저장'
                if confirm:
                    errors=self.confirmation_issues(v,before)
                    if errors:raise ShippingError('\n'.join(errors))
                    action='재확정'if v['reactivation']else'정정'if before and before['first_confirmed_at']else'판매 확정'
                    v['state']='confirmed';v['confirmed_at']=at;v['first_confirmed_at']=v['first_confirmed_at']or at;v['reactivation']=False
                validate(v)
                identifier=old['id']if old else uuid4().hex
                self._write(identifier,(old['revision']if old else 0)+1,old['created_at']if old else at,v,action,operation_id,at)
        except sqlite3.Error as exc:raise ShippingError('판매 기록을 저장하지 못했습니다. 기존 자료와 입력은 유지합니다. 저장 위치·권한·여유 공간을 확인하고 다시 시도해 주세요.')from exc
        return self.get(identifier)

    def cancel(self,identifier,revision,why):
        if not text(why).strip():raise ShippingError('취소 사유를 입력해 주세요.')
        try:
            with self.owner._transaction():
                r=self.get(identifier);v=r['value']
                if r['revision']!=revision:raise ShippingError('판매 기록이 변경되었습니다. 최신 기록을 확인해 주세요.')
                if v['state']!='confirmed':raise ShippingError('확정한 판매만 취소할 수 있습니다. 검수 사본은 그대로 보관됩니다.')
                v['state']='cancelled';v['reason']=why;v['reactivation']=False;validate(v)
                self._write(identifier,revision+1,r['created_at'],v,'취소',uuid4().hex,timestamp())
        except sqlite3.Error as exc:raise ShippingError('판매 취소를 저장하지 못했습니다. 기존 기록과 사유는 유지합니다.')from exc
        return self.get(identifier)

    @database_read
    def history(self,identifier):
        self.get(identifier);result=[]
        for row in self.c.execute('SELECT revision,at,action,payload_json FROM sales_revisions WHERE sale_id=? ORDER BY revision',(identifier,)):
            value=unpack(row['payload_json']);validate(value);result.append(dict(revision=row['revision'],at=row['at'],action=row['action'],value=value))
        return result

    def _where(self,on_day=None,company_id='',customer_id='',state='',query='',undated=True):
        values=[];clauses=[]
        if on_day is not None:
            clauses.append('(h.day=?'+(" OR h.day=''"if undated else'')+')');values.append(day(on_day,optional=False))
        for key,v in [('company_id',company_id),('customer_id',customer_id),('state',state)]:
            text(v)
            if v:clauses.append('h.'+key+'=?');values.append(v)
        if state and state not in ('draft','confirmed','cancelled'):raise ShippingError('판매 조회 상태를 다시 선택해 주세요.')
        text(query)
        if query:clauses.append('instr(h.search_text,?)>0');values.append(query.casefold())
        return (' WHERE '+' AND '.join(clauses)if clauses else''),values

    @database_read
    def listing(self,*,limit=100,offset=0,**filters):
        if type(limit)is not int or not 1<=limit<=100 or type(offset)is not int or offset<0:raise ShippingError('조회 범위를 다시 확인해 주세요.')
        where,args=self._where(**filters);ids=[r[0]for r in self.c.execute('SELECT h.id FROM sales_records h JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision'+where+' ORDER BY h.day,h.created_at,h.id LIMIT ? OFFSET ?',(*args,limit,offset))]
        return [self.get(i)for i in ids]

    @database_read
    def summary(self,**filters):
        where,args=self._where(**filters);groups={};count=boxes=rows=0
        for row in self.c.execute('SELECT r.payload_json FROM sales_records h JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision'+where,args):
            v=unpack(row[0]);validate(v);rows+=1
            if v['state']!='confirmed':continue
            count+=1
            for l in v['lines']:
                a=amounts(l);boxes+=a['boxes'];key=(v['parties']['company_id'],l['tax'])
                entry=groups.setdefault(key,dict(company_name=v['parties']['company_name'],tax=l['tax'],amount='0'))
                entry['amount']=exact_sum([entry['amount'],l['final']])
        return dict(rows=rows,confirmed=count,boxes=boxes,groups=[dict(company_id=k[0],**v)for k,v in groups.items()])

    @database_read
    def candidates(self,query='',*,limit=100,offset=0):
        text(query)
        if type(limit)is not int or not 1<=limit<=100 or type(offset)is not int or offset<0:raise ShippingError('출고 조회 범위를 다시 확인해 주세요.')
        visible=visible_clause(self.c)
        return [dict(r)for r in self.c.execute('SELECT s.id,s.customer,s.shipping_company,s.loading_date,s.unloading_date,s.status,h.id AS sale_id,h.state AS sale_state,(SELECT count(*) FROM items i WHERE i.shipment_id=s.id) AS item_count FROM shipments s LEFT JOIN sales_records h ON h.source_shipment=s.id WHERE '+visible+' AND instr(s.search_text,?)>0 ORDER BY s.created_at,s.id LIMIT ? OFFSET ?',(query.casefold(),limit,offset))]
