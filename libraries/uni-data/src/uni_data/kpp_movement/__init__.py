"""Explicit outgoing/return records. No accounts, opening or balance arithmetic."""
from uuid import uuid4
from ..shipping_store import ShippingError,timestamp,database_read
from ..pallets.common import pack,unpack,operation,reason,master_snapshot,identity,day,text
from .schema import FIELDS,validate_value,validate_payload,search_text


class MovementStore:
    def __init__(self,owner):self.owner=owner
    @property
    def connection(self):return self.owner.connection
    @property
    def c(self):
        if self.owner.connection is None:raise ShippingError('닫힌 출납 자료입니다. 다시 열어 주세요.')
        return self.owner.connection

    def _get(self,identifier):
        row=self.c.execute('SELECT h.*,r.payload_json FROM kpp_movement_records h JOIN kpp_movement_revisions r ON r.movement_id=h.id AND r.revision=h.revision WHERE h.id=?',(identifier,)).fetchone()
        if row is None:raise ShippingError('출납 기록을 찾지 못했습니다. 목록을 다시 확인해 주세요.')
        result=dict(row);result.update(unpack(result.pop('payload_json')));return result

    @database_read
    def get(self,identifier):return self._get(identifier)

    @database_read
    def history(self,identifier):
        self._get(identifier)
        return [dict(r,payload=unpack(r['payload_json'])) for r in self.c.execute('SELECT * FROM kpp_movement_revisions WHERE movement_id=? ORDER BY revision',(identifier,))]

    @database_read
    def list(self,*,start='',end='',kind='',query=''):
        clauses=[];args=[]
        for value,op in ((start,'>='),(end,'<=')):
            if value:clauses.append('day'+op+'?');args.append(day(value))
        if start and end and day(start)>day(end):raise ShippingError('조회 시작일과 종료일을 확인해 주세요.')
        if kind:
            if kind not in ('out','return'):raise ShippingError('출고·회수 조회 구분을 확인해 주세요.')
            clauses.append('kind=?');args.append(kind)
        if query:clauses.append('instr(search_text,?)>0');args.append(text(query).casefold())
        ids=[r[0] for r in self.c.execute('SELECT id FROM kpp_movement_records'+(' WHERE '+' AND '.join(clauses) if clauses else '')+' ORDER BY day,created_at,id',args)]
        return [self._get(i) for i in ids]

    def health(self,record):
        try:
            p=record['parties'];fresh=master_snapshot(self.owner,p['company_id'],p['customer_id'],p['place_id'],active=False)
            if identity(p)!=identity(fresh):return '연결 확인 필요 · 당시 정보와 다름'
            if not fresh['active']:return '사용 중지된 거래처·장소 또는 업체 · 당시 기록 보존'
        except ShippingError:return '복원·기준정보 변경으로 연결 확인 필요'
        return ''

    def _prior_out(self,v,parties,exclude):
        args=tuple(v[k] for k in ('company_id','customer_id','place_id'))+(v['day'],exclude or '')
        for r in self.c.execute("SELECT h.id,r.payload_json FROM kpp_movement_records h JOIN kpp_movement_revisions r ON r.movement_id=h.id AND r.revision=h.revision WHERE h.company_id=? AND h.customer_id=? AND h.place_id=? AND h.day<=? AND h.id!=? AND h.kind='out' AND h.state='active'",args):
            p=unpack(r['payload_json'])
            if identity(p['parties'])==identity(parties) and all(p['value'][k]==v[k] for k in ('pallet_kind','size')):return True
        # Historical valid outgoing is evidence only; never project its balance.
        for r in self.c.execute('SELECT a.snapshot_json,r.payload_json FROM pallet_entries e JOIN pallet_accounts a ON a.id=e.account_id JOIN pallet_entry_revisions r ON r.entry_id=e.id AND r.revision=e.revision'):
            p=unpack(r['payload_json']);a=p['account_snapshot']
            if p['state']=='active' and p['kind']=='out' and p['day']<=v['day'] and identity(a)==identity(parties) and a['kind']==v['pallet_kind'] and a['size']==v['size']:return True
        return False

    def save(self,value,*,identifier=None,revision=0,why='',operation_id=None,cancel=False):
        self.c  # Closed stores fail with the same user-facing error as reads.
        validate_value(value);key=operation(operation_id)
        if type(cancel) is not bool or identifier is not None and not isinstance(identifier,str):raise ShippingError('출납 저장 대상을 확인해 주세요.')
        if type(revision) is not int or revision<0 or bool(identifier)!=bool(revision):raise ShippingError('출납 변경 정보를 확인해 주세요.')
        if revision:reason(why)
        elif cancel:raise ShippingError('저장한 출납만 취소할 수 있습니다.')
        request=dict(value=value,state='cancelled' if cancel else 'active',reason=why,expected_revision=revision,target=identifier or '')
        with self.owner._transaction():
            retry=self.c.execute('SELECT movement_id,payload_json FROM kpp_movement_revisions WHERE operation_id=?',(key,)).fetchone()
            if retry:
                previous=unpack(retry['payload_json'])
                if any(previous[k]!=v for k,v in request.items()):raise ShippingError('같은 저장 작업의 내용이 달라졌습니다. 입력을 유지하고 다시 확인해 주세요.')
                return self._get(retry['movement_id'])
            old=self._get(identifier) if identifier else None
            if old and (old['revision']!=revision or old['state']=='cancelled'):raise ShippingError('다른 창의 정정·취소가 먼저 저장되었습니다. 입력을 유지하고 최신 기록을 확인해 주세요.')
            same_scope=old and all(value[k]==old['value'][k] for k in ('company_id','customer_id','place_id'))
            parties=old['parties'] if same_scope else master_snapshot(self.owner,value['company_id'],value['customer_id'],value['place_id'],active=False)
            if cancel:
                if value!=old['value']:raise ShippingError('취소할 기록의 값이 변경되었습니다. 최신 기록을 확인해 주세요.')
            elif not old or any(value[k]!=old['value'][k] for k in ('company_id','customer_id','place_id','kind','day','pallet_kind','size')):
                fresh=master_snapshot(self.owner,value['company_id'],value['customer_id'],value['place_id'],active=False)
                if not self.owner.references.get('companies',value['company_id'])['active']:raise ShippingError('사용 중인 우리 업체를 선택해 주세요.')
                if identity(fresh)!=identity(parties):raise ShippingError('당시 연결 정보가 달라졌습니다. 업체·거래처·장소를 확인한 뒤 직접 다시 선택해 주세요.')
                if not fresh['active'] and (value['kind']!='return' or not self._prior_out(value,parties,identifier)):raise ShippingError('사용 중지 거래처·장소는 같은 업체·거래처·장소·종류·규격의 과거 유효 출고가 있을 때만 회수할 수 있습니다. 잔량은 계산하지 않습니다.')
            payload=dict(request,parties=parties);validate_payload(payload)
            ident=identifier or uuid4().hex;at=timestamp();n=revision+1
            projection=tuple(value[k] for k in ('day','kind','company_id','customer_id','place_id'))+(payload['state'],at,search_text(payload))
            if old:self.c.execute('UPDATE kpp_movement_records SET revision=?,day=?,kind=?,company_id=?,customer_id=?,place_id=?,state=?,updated_at=?,search_text=? WHERE id=? AND revision=?',(n,*projection,ident,revision))
            else:self.c.execute('INSERT INTO kpp_movement_records(id,revision,day,kind,company_id,customer_id,place_id,state,updated_at,search_text,created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(ident,n,*projection,at))
            self.c.execute('INSERT INTO kpp_movement_revisions VALUES(?,?,?,?,?,?)',(ident,n,at,'register' if not old else 'cancel' if cancel else 'correct',key,pack(payload)))
            return self._get(ident)
