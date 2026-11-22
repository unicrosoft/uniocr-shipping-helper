"""Synthetic memory-only sales proposal. Not a persistence or accounting module."""
from copy import deepcopy
from datetime import date
from decimal import Decimal, localcontext, InvalidOperation

DAY='2026-11-22'
TAX={'excluded':'세금 별도','included':'세금 포함','unknown':'세금 미확인'}
STATES={'draft':'검수 중','confirmed':'판매 확정','cancelled':'취소'}


class ProposalError(ValueError):pass


def total(values):
    vals=[Decimal(v) for v in values]
    with localcontext() as ctx:
        ctx.prec=max([28]+[len(v.as_tuple().digits)+abs(v.as_tuple().exponent)+8 for v in vals])+len(str(len(vals)))
        return format(sum(vals,Decimal(0)),'f')


def money(value):
    if value=='':return '미정'
    left,dot,right=format(Decimal(value),'f').partition('.')
    return format(int(left),',')+(dot+right if dot else '')


def line(name,qty,price,tax='excluded',manual='',note=''):
    return dict(name=name,spec='합성 규격',quantity=qty,unit='박스',unit_price=price,tax=tax,manual_amount=manual,note=note)


def numbers(item):
    raw=item['quantity']
    if item['unit']!='박스' or not raw.isascii() or not raw.isdigit():raise ProposalError('명확한 박스 수를 확인해 주세요. 원래 수량 표현은 유지합니다.')
    for key in ('unit_price','manual_amount'):
        v=item[key]
        if not v and key=='manual_amount':continue
        try:
            if not v or not v.isascii() or any(c not in '0123456789.' for c in v):raise ValueError()
            n=Decimal(v)
            if not n.is_finite()or n<0:raise ValueError()
        except (InvalidOperation,ValueError):raise ProposalError('박스당 단가·금액을 확인해 주세요. 미정을 0으로 채우지 않습니다.') from None
    with localcontext()as ctx:
        ctx.prec=max(28,len(raw)+len(item['unit_price'])+8)
        calculated=format(Decimal(raw)*Decimal(item['unit_price']),'f')
    return calculated,item['manual_amount']or calculated


def basis(source):
    return {k:deepcopy(source[k])for k in ('company','customer','place','loading','unloading','lines')}


def snapshot(record):
    return {k:deepcopy(record[k])for k in ('source','day','state','company','customer','place','lines','source_basis','memo')}


class PreviewState:
    def __init__(self):
        self.sources={
          'a':dict(company='합성 우리 업체 A',customer='합성 거래처 A',place='합성시 사천 물류센터',loading='2026-11-21',unloading=DAY,lines=[line('합성 종이컵 A','65','14000',manual='900000',note='수기 금액 직접 확인'),line('합성 종이컵 B','80','10000')],memo='원문 보존'),
          'b':dict(company='합성 우리 업체 A',customer='합성 거래처 B',place='합성시 납품처 B',loading=DAY,unloading='2026-11-23',lines=[line('합성 상조용품','30','12000','included')],memo='기존 완료 이력 보존'),
          'c':dict(company='합성 우리 업체 A',customer='합성 거래처 C',place='합성시 납품처 C',loading='2026-11-24',unloading='2026-11-25',lines=[line('수량 확인할 품목','2박스+낱개3','')],memo='OCR 수량 표현 그대로'),
          'd':dict(company='합성 우리 업체 A',customer='합성 거래처 D',place='합성시 납품처 D',loading=DAY,unloading='2026-11-23',lines=[line('변경 대조 품목','20','15000')],memo='메모'),
          'e':dict(company='합성 우리 업체 B',customer='합성 거래처 E',place='합성시 납품처 E',loading=DAY,unloading=DAY,lines=[line('취소 이력 품목','10','10000')],memo='원래 출고 유지'),
          'f':dict(company='합성 우리 업체 A',customer='합성 신규 거래처',place='합성시 신규 납품처',loading='2026-11-24',unloading='2026-11-25',lines=[line('새 판매 후보 품목','12','12500')],memo='원출고는 유지'),
        }
        self.records=[];self.serial=0;self.fail_save=False
        self.current_prices={'합성 종이컵 A':'20000','합성 종이컵 B':'11000'}
        for key,state,day in [('a','confirmed',DAY),('b','confirmed',DAY),('c','draft',''),('d','confirmed',DAY),('e','cancelled',DAY)]:
            r=self.candidate(key);r.update(state=state,day=day);self.serial+=1;r['id']=self.serial
            r['history']=[dict(revision=1,action=STATES[state],reason='합성 최초 기록',day=day,at='2026-11-22 10:20',lines=deepcopy(r['lines']))]
            if state=='cancelled':
                r['history'][0]['action']='판매 확정'
                r['history'].append(dict(revision=2,action='취소',reason='합성 중복 확인 후 취소',day=day,at='2026-11-22 10:30',lines=deepcopy(r['lines'])))
            for h in r['history']:
                h['values']=snapshot(r);h['values']['state']='confirmed'if h['action']=='판매 확정'else state
            self.records.append(r)
        self.sources['d']['lines'][0]['quantity']='25'

    def candidate(self,key):
        s=self.sources[key]
        return dict(id=None,source=key,day='',state='draft',company=s['company'],customer=s['customer'],place=s['place'],lines=deepcopy(s['lines']),source_basis=basis(s),memo='',history=[])

    def source_changes(self,record):
        s=self.sources.get(record['source'])
        if s is None:return ['연결한 출고를 찾을 수 없음 · 당시 값 보존']
        old=record['source_basis'];now=basis(s);changes=[]
        for key,caption in [('company','우리 업체'),('customer','거래처'),('place','납품 장소'),('loading','상차 예정일'),('unloading','하차 예정일'),('lines','품목·수량·출고 계산')]:
            if old[key]!=now[key]:changes.append(caption+' 변경')
        return changes

    def issues(self,record):
        reasons=[]
        try:
            if not record['day']or date.fromisoformat(record['day']).isoformat()!=record['day']:raise ValueError()
        except ValueError:reasons.append('판매일을 직접 선택해 주세요.')
        if not record['lines']:reasons.append('품목이 없습니다.')
        for i,item in enumerate(record['lines'],1):
            try:numbers(item)
            except ProposalError as exc:reasons.append(str(i)+'행: '+str(exc))
        return reasons

    def linked(self,key):return next((r for r in self.records if r['source']==key),None)

    def save(self,draft,*,confirm=False,why=''):
        if self.fail_save:raise ProposalError('합성 저장 실패 · 입력과 기존 기록은 유지합니다. 다시 시도해 주세요.')
        old=next((r for r in self.records if r['id']==draft['id']),None)
        if old is None and self.linked(draft['source']):raise ProposalError('이미 판매 이력이 있는 출고입니다. 기존 기록에서 확인해 주세요.')
        if old and old['state']=='cancelled':raise ProposalError('취소 후 재확정 방식은 별도 검토 대상입니다. 기존 기록은 유지합니다.')
        if old and old['state']!='draft'and not why.strip():raise ProposalError('정정 사유를 입력해 주세요. 이전 값은 이력에 남습니다.')
        if old and old['state']!='draft'and not confirm:raise ProposalError('확정 기록은 사유를 남겨 정정 확정해야 합니다.')
        if confirm and self.issues(draft):raise ProposalError('\n'.join(self.issues(draft)))
        result=deepcopy(draft)
        if old:
            result['history']=deepcopy(old['history']);self.records.remove(old)
        else:self.serial+=1;result['id']=self.serial
        result['state']='confirmed'if confirm else 'draft'
        result['history'].append(dict(revision=len(result['history'])+1,action='정정'if old and old['state']!='draft'else STATES[result['state']],reason=why.strip()or'사용자 직접 저장',day=result['day'],at='2026-11-22 11:00',lines=deepcopy(result['lines']),values=snapshot(result)))
        self.records.append(result);return result

    def cancel(self,identifier,why):
        if not why.strip():raise ProposalError('취소 사유가 필요합니다.')
        if self.fail_save:raise ProposalError('합성 취소 실패 · 기존 기록은 유지합니다.')
        r=next(r for r in self.records if r['id']==identifier)
        if r['state']=='cancelled':raise ProposalError('이미 취소된 기록입니다.')
        r['state']='cancelled';r['history'].append(dict(revision=len(r['history'])+1,action='취소',reason=why,day=r['day'],at='2026-11-22 11:30',lines=deepcopy(r['lines']),values=snapshot(r)))

    def query(self,day=DAY,*,company='',text='',state='',undated=True):
        return [r for r in self.records if (r['day']==day or undated and not r['day'])and(not company or r['company']==company)and(not state or r['state']==state)and text.casefold()in(r['customer']+' '+r['place']+' '.join(i['name']for i in r['lines'])).casefold()]

    def summary(self,records):
        groups={};boxes=0;count=0
        for r in records:
            if r['state']!='confirmed':continue
            count+=1
            for item in r['lines']:
                _,amount=numbers(item);groups.setdefault((r['company'],item['tax']),[]).append(amount);boxes+=int(item['quantity'])
        return dict(count=count,boxes=boxes,groups={k:total(v)for k,v in groups.items()})
