"""Explicit actual movements; exact day-end projections with optimistic revisions."""
from collections import defaultdict
from copy import deepcopy
from uuid import uuid4
from .common import (database_read,ShippingError,timestamp,pack,unpack,text,number,day,reason,
    operation,master_snapshot,identity,UNCHANGED)

KINDS={'opening':'기초 잔량','out':'출고','return':'회수','adjust':'수량 조정'}


class Ledger:
    @database_read
    def account(self,identifier):
        row=self.c.execute('SELECT * FROM pallet_accounts WHERE id=?',(identifier,)).fetchone()
        if row is None:raise ShippingError('파레트 계정을 찾지 못했습니다. 목록을 다시 확인해 주세요.')
        snapshot=unpack(row['snapshot_json'])
        if not all(isinstance(snapshot.get(k),str) and snapshot[k] for k in ('company_id','customer_id','place_id','kind','size')):
            raise ShippingError('파레트 계정의 범위를 확인하지 못했습니다.')
        for key in ('company_name','customer_name','place_name','company_business','customer_business','place_address'):
            if key not in snapshot:raise ShippingError('파레트 계정의 당시 정보를 확인하지 못했습니다.')
            text(snapshot[key])
        expected=pack([snapshot[k] for k in ('company_id','customer_id','place_id','kind','size')])
        if row['scope_key']!=expected:raise ShippingError('파레트 계정과 범위의 연결을 확인하지 못했습니다.')
        return dict(snapshot,id=row['id'],revision=row['revision'],created_at=row['created_at'])

    @database_read
    def accounts(self):
        return [self.account(r[0]) for r in self.c.execute('SELECT id FROM pallet_accounts ORDER BY created_at,id')]

    def account_health(self,a):
        try:
            fresh=master_snapshot(self.owner,a['company_id'],a['customer_id'],a['place_id'],active=False)
            if identity(fresh)!=identity(a):return '기준정보 변경 · 연결 확인 필요'
            if not fresh['active']:return '사용 중지 · 기존 계정 회수만 가능'
        except ShippingError:return '복원 후 연결 확인 필요'
        return ''

    def create_account(self,company_id,customer_id,place_id,kind,size):
        kind=text(kind).strip();size=text(size).strip()
        if not kind or not size:raise ShippingError('파레트 종류와 규격을 확인해 주세요.')
        with self.owner._transaction():
            snapshot=master_snapshot(self.owner,company_id,customer_id,place_id)
            scope=pack([company_id,customer_id,place_id,kind,size])
            existing=self.c.execute('SELECT id FROM pallet_accounts WHERE scope_key=?',(scope,)).fetchone()
            if existing:raise ShippingError('동일한 업체·거래처·장소·종류·규격 계정이 있습니다. 기존 계정을 선택해 주세요.')
            identifier=uuid4().hex;snapshot.update(kind=kind,size=size)
            self.c.execute('INSERT INTO pallet_accounts VALUES(?,?,?,?,?)',(identifier,scope,1,timestamp(),pack(snapshot)))
            self.event(identifier,'계정 등록',dict(after=snapshot))
        return self.account(identifier)

    def check_entry_account(self,a,kind,*,existing=False):
        if existing:return
        fresh=master_snapshot(self.owner,a['company_id'],a['customer_id'],a['place_id'],active=False)
        if identity(fresh)!=identity(a):raise ShippingError('계정과 기준정보의 연결을 재확인해 주세요.')
        if not fresh['active'] and kind!='return':raise ShippingError('사용 중지된 거래처·장소는 기존 계정의 회수만 가능합니다.')

    def relink_account(self,identifier,revision,company_id,customer_id,place_id,*,why):
        reason(why)
        with self.owner._transaction():
            previous=self.account(identifier)
            if previous['revision']!=revision:raise ShippingError('다른 창에서 계정이 변경되었습니다. 입력을 유지하고 다시 확인해 주세요.')
            fresh=master_snapshot(self.owner,company_id,customer_id,place_id)
            fresh.update(kind=previous['kind'],size=previous['size'])
            scope=pack([company_id,customer_id,place_id,fresh['kind'],fresh['size']])
            other=self.c.execute('SELECT id FROM pallet_accounts WHERE scope_key=? AND id<>?',(scope,identifier)).fetchone()
            if other:raise ShippingError('같은 범위의 계정이 있습니다. 자동으로 합치지 않습니다.')
            self.c.execute('UPDATE pallet_accounts SET scope_key=?,snapshot_json=?,revision=revision+1 WHERE id=?',(scope,pack(fresh),identifier))
            self.event(identifier,'계정 연결 정정',dict(before=previous,after=fresh,reason=why))
        return self.account(identifier)

    @database_read
    def entry(self,identifier):
        row=self.c.execute('SELECT h.id,h.account_id,h.revision,r.payload_json FROM pallet_entries h JOIN pallet_entry_revisions r ON r.entry_id=h.id AND r.revision=h.revision WHERE h.id=?',(identifier,)).fetchone()
        if row is None:raise ShippingError('파레트 이동 기록을 찾지 못했습니다.')
        value=unpack(row['payload_json']);self._validate_entry(value)
        if value['account_id']!=row['account_id']:raise ShippingError('이동 기록의 계정 연결을 확인하지 못했습니다.')
        return dict(value,id=row['id'],revision=row['revision'])

    @database_read
    def entries(self,account_id=None):
        rows=self.c.execute('SELECT id FROM pallet_entries'+(' WHERE account_id=?' if account_id else '')+' ORDER BY rowid',(account_id,) if account_id else ())
        return [self.entry(r[0]) for r in rows]

    def _validate_entry(self,v):
        if not isinstance(v,dict) or not {'kind','state','direction','day','quantity','memo','reason','account_id','account_snapshot'}<=v.keys():raise ShippingError('파레트 이동 기록의 내용을 확인하지 못했습니다.')
        if v.get('kind') not in KINDS or v.get('state') not in ('active','cancelled') or type(v.get('direction')) is not int or v.get('direction') not in (-1,1):raise ShippingError('파레트 이동 구분을 확인해 주세요.')
        day(v['day']);number(v['quantity'],zero=v['kind']=='opening');text(v['memo']);text(v['reason'])
        if v['kind']=='adjust':reason(v['reason'])
        if v['kind'] in ('opening','out') and v['direction']!=1 or v['kind']=='return' and v['direction']!=-1:raise ShippingError('파레트 이동 방향을 다시 확인해 주세요.')

    @database_read
    def project(self,account_id,*,on_day=None,replacement=None):
        self.account(account_id)
        if on_day is not None:day(on_day)
        entries=self.entries(account_id)
        if replacement:
            entries=[e for e in entries if e['id']!=replacement.get('id')]
            if replacement['account_id']==account_id:entries.append(replacement)
        entries=[e for e in entries if e['state']=='active']
        openings=[e for e in entries if e['kind']=='opening']
        if not openings:
            if entries:raise ShippingError('기초 잔량 없이 이동을 저장할 수 없습니다. 기존 기초를 유지해 주세요.')
            return dict(confirmed=False,balance=None,days=[],opening=0,out=0,returns=0,adjust=0)
        if len(openings)!=1:raise ShippingError('유효한 기초 잔량은 계정당 하나입니다. 기존 기초를 정정해 주세요.')
        start=openings[0]['day'];daily=defaultdict(int)
        total=dict(opening=0,out=0,returns=0,adjust=0)
        for e in entries:
            self._validate_entry(e)
            if e['day']<start:raise ShippingError('기초 기준일 이전의 이동입니다. 기초 기준일부터 확인해 주세요.')
            n=number(e['quantity'],zero=e['kind']=='opening')*e['direction'];daily[e['day']]+=n
            if on_day is None or e['day']<=on_day:total[{'return':'returns'}.get(e['kind'],e['kind'])]+=abs(n) if e['kind']=='return' else n
        running=0;result=[];selected=0
        for when,delta in sorted(daily.items()):
            running+=delta
            if running<0:raise ShippingError(when+' 일자 마감 잔량이 '+str(running)+'장입니다. 이후 날짜까지 음수가 되지 않도록 확인해 주세요.')
            result.append(dict(day=when,balance=running))
            if on_day is None or when<=on_day:selected=running
        return dict(confirmed=on_day is None or start<=on_day,balance=selected if on_day is None or start<=on_day else None,days=result,**total)

    def save_entry(self,account_id,kind,effective_day,quantity,*,direction=1,memo='',why='',identifier=None,revision=0,operation_id=None,source=UNCHANGED,files=(),cancel=False):
        if type(revision) is not int or revision<0 or identifier is None and revision!=0:raise ShippingError('저장 이력을 다시 확인해 주세요.')
        op=operation(operation_id)
        with self.owner._transaction():
            if identifier is None:
                duplicate=self.c.execute('SELECT id FROM pallet_entries WHERE operation_id=?',(op,)).fetchone()
                if duplicate:raise ShippingError('이 저장 작업은 이미 반영됐습니다. 목록에서 확인해 주세요.')
            old=self.entry(identifier) if identifier else None
            if old and (old['revision']!=revision or old['state']=='cancelled'):raise ShippingError('이미 정정·취소된 기록입니다. 입력을 유지하고 목록을 다시 확인해 주세요.')
            if old:reason(why)
            a=self.account(account_id)
            self.check_entry_account(a,kind,existing=bool(old))
            if cancel:
                v={k:v for k,v in old.items() if k not in ('id','revision')};v.update(state='cancelled',reason=why)
            else:
                v=dict(account_id=account_id,account_snapshot=a,kind=kind,day=day(effective_day),quantity=text(quantity),direction=(-1 if kind=='return' else direction),memo=text(memo),reason=text(why),state='active')
            self._validate_entry(v)
            identifier=identifier or uuid4().hex
            candidate=dict(v,id=identifier)
            self.project(v['account_id'],replacement=candidate)
            if old and old['account_id']!=v['account_id']:
                removed=dict(old,state='cancelled');self.project(old['account_id'],replacement=removed)
            previous=self.source(identifier) if old else None
            if source is UNCHANGED:source=previous
            # Cancellation keeps its already-owned historical evidence. A
            # manually relinked account must not force that evidence to be
            # discarded/rebound merely to cancel an old movement.
            if not (cancel and source==previous):self.check_source(source,a,previous)
            action='이동 취소' if cancel else '이동 정정' if old else KINDS[kind]+' 등록'
            if old:self.c.execute('UPDATE pallet_entries SET account_id=?,revision=revision+1 WHERE id=?',(v['account_id'],identifier))
            else:
                self.c.execute('INSERT INTO pallet_owners VALUES(?,?,?)',(identifier,'entry',timestamp()))
                self.c.execute('INSERT INTO pallet_entries VALUES(?,?,?,?)',(identifier,account_id,1,op))
            self.c.execute('INSERT INTO pallet_entry_revisions VALUES(?,?,?,?,?)',(identifier,revision+1,timestamp(),action,pack(v)))
            self._insert_files(identifier,files)
            self.write_source(identifier,source,previous,copy_proof=True)
            self.event(identifier,action,dict(before=old,after=v,reason=why))
        return self.entry(identifier)
