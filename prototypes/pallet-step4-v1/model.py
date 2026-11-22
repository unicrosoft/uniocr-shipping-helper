"""Synthetic, memory-only proposals. Not a production ledger or storage adapter."""
from copy import deepcopy
from datetime import date

DAY='2026-11-19'
ACCOUNTS={
 'a':dict(company='합성 우리 업체 A',customer='합성 거래처 A',place='사천 물류센터',system='KPP',kind='플라스틱',size='1100×1100'),
 'b':dict(company='합성 우리 업체 A',customer='합성 거래처 A',place='청주 납품지',system='KPP',kind='플라스틱',size='1100×1100'),
 'c':dict(company='합성 우리 업체 A',customer='합성 거래처 A',place='추가 납품지',system='KPP',kind='플라스틱',size='1100×1100'),
 'other-size':dict(company='합성 우리 업체 A',customer='합성 거래처 A',place='사천 물류센터',system='KPP',kind='플라스틱',size='1200×1000'),
 'other-company':dict(company='합성 우리 업체 B',customer='합성 거래처 A',place='사천 물류센터',system='KPP',kind='플라스틱',size='1100×1100'),
}
KINDS={'opening':'기초 잔량','out':'출고','return':'회수','adjust':'조정'}


class ProposalError(ValueError):pass


def integer(raw,*,zero=False):
    if not isinstance(raw,str) or not raw.isascii() or not raw.isdigit() or len(raw)>12:
        raise ProposalError('수량은 확인한 정수로 입력해 주세요. 미정을 0으로 바꾸지 않습니다.')
    n=int(raw)
    if not zero and n==0:raise ProposalError('실제 이동 수량은 1장 이상으로 입력해 주세요.')
    return n


class PreviewState:
    def __init__(self):
        self.accounts=deepcopy(ACCOUNTS);self.events=[];self.history=[];self.serial=0;self.fail_save=False
        for account,day,kind,qty,note in (
            ('a','2026-11-01','opening',10,'확인한 기초 잔량'),('a','2026-11-12','out',5,'합성 출고 A-001'),
            ('a','2026-11-18','return',3,'실제 회수 확인'),('b','2026-11-01','opening',20,'확인한 기초 잔량'),
            ('b','2026-11-12','out',4,'합성 출고 A-002'),('b','2026-11-18','return',5,'실제 회수 확인'),
            ('b',DAY,'adjust',-1,'대조 후 1장 감소'),('other-size','2026-11-01','opening',8,'다른 규격'),
            ('other-company','2026-11-01','opening',7,'다른 업체')):
            self.serial+=1;self.events.append(dict(id=self.serial,account=account,day=day,kind=kind,quantity=qty,note=note,revision=1))
        self.aj_documents=[dict(number='AJ-합성-001',written=12,ocr=10,reviewed=12,actual=None,
            note='원본 기재 12판 / OCR 후보 10판을 사용자가 12판으로 검수한 합성 예시',linked=False),
            dict(number='AJ-합성-002',written=3,ocr=3,reviewed=None,actual=None,note='합성 미검수 전표',linked=False)]
        self.selected_aj=0

    @property
    def aj(self):return self.aj_documents[self.selected_aj]

    def totals(self,account,day=DAY,events=None):
        events=self.events if events is None else events
        rows=[e for e in events if e['account']==account and e['day']<=day]
        opening=next((e for e in rows if e['kind']=='opening'),None)
        if opening is None:return dict(opening=None,out=None,returned=None,adjust=None,balance=None)
        values=dict(opening=opening['quantity'],out=0,returned=0,adjust=0)
        for e in rows:
            if e['kind']!='opening':values[{'out':'out','return':'returned','adjust':'adjust'}[e['kind']]]+=e['quantity']
        values['balance']=values['opening']+values['out']-values['returned']+values['adjust']
        return values

    def visible_accounts(self,company='합성 우리 업체 A',size='1100×1100',customer='합성 거래처 A'):
        return [key for key,a in self.accounts.items() if (a['company'],a['size'],a['customer'],a['kind'],a['system'])==(company,size,customer,'플라스틱','KPP')]

    def summary(self,company='합성 우리 업체 A',size='1100×1100',day=DAY):
        values=[self.totals(key,day)['balance'] for key in self.visible_accounts(company,size)]
        return dict(known=sum(v for v in values if v is not None),unknown=sum(v is None for v in values))

    def prepare(self,account,day,kind,raw,sign=1,note='',replace_id=None):
        date.fromisoformat(day)
        if account not in self.accounts or kind not in KINDS:raise ProposalError('장소와 기록 구분을 직접 선택해 주세요.')
        qty=integer(raw,zero=kind=='opening')
        if kind=='adjust':
            if sign not in (-1,1) or not note.strip():raise ProposalError('조정 방향과 사유를 입력해 주세요. 사유 필수는 설계 제안입니다.')
            qty*=sign
        old=next((e for e in self.events if e['id']==replace_id),None) if replace_id else None
        if replace_id and (old is None or old['account']!=account):raise ProposalError('정정할 기존 기록을 다시 선택해 주세요.')
        candidate=dict(id=old['id'] if old else self.serial+1,account=account,day=day,kind=kind,quantity=qty,note=note,revision=(old['revision']+1 if old else 1))
        rows=[e for e in self.events if e['id']!=replace_id]+[candidate]
        subset=[e for e in rows if e['account']==account]
        starts=[e for e in subset if e['kind']=='opening']
        if not starts:raise ProposalError('기초 잔량이 미등록입니다. 실제 확인한 기초를 먼저 등록해 주세요.')
        if len(starts)>1:raise ProposalError('기초 잔량은 한 번만 등록합니다. 기존 기초는 정정으로 변경해 주세요.')
        if any(e['day']<starts[0]['day'] for e in subset):raise ProposalError('기초 기준일보다 앞선 이동이 있습니다. 기초 날짜를 먼저 확인해 주세요.')
        for d in sorted({e['day'] for e in subset}):
            value=self.totals(account,d,rows)['balance']
            if value is not None and value<0:raise ProposalError(d.replace('-','.')+' 마감 잔량 '+str(value)+'장 · 음수가 되어 저장할 수 없습니다.')
        return candidate,rows

    def save(self,*args,**kwargs):
        event,rows=self.prepare(*args,**kwargs)
        if self.fail_save:raise ProposalError('합성 저장 오류 · 입력은 유지됩니다. 기존 기록은 바뀌지 않았습니다.')
        old=next((e for e in self.events if e['id']==event['id']),None)
        self.history.append(dict(before=deepcopy(old),after=deepcopy(event)))
        self.events=rows;self.serial=max(self.serial,event['id']);return event

    def confirm_aj(self,raw,*,actual=False):
        qty=integer(raw,zero=True)
        self.history.append(dict(action='AJ 실제 수량 확인' if actual else 'AJ 기재 수량 검수',before=deepcopy(self.aj)))
        self.aj['actual' if actual else 'reviewed']=qty
        # No KPP event, checklist completion or shipment edit is generated here.
