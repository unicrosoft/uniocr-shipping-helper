"""Synthetic customer sales-ledger proposal. No database or fax connection."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from decimal import Decimal,localcontext
from html import escape

TAX={'included':'세금 포함','excluded':'세금 별도','unknown':'세금 미확인'}


@dataclass(frozen=True)
class Spec:
    start:str='2026-11-01'
    end:str='2026-11-30'
    company:str='all'
    query:str=''

    def validate(self):
        try:
            if date.fromisoformat(self.start).isoformat()!=self.start or date.fromisoformat(self.end).isoformat()!=self.end or self.start>self.end:raise ValueError()
        except (TypeError,ValueError):raise ValueError('조회 시작일과 종료일을 확인해 주세요. 기존 표시는 유지합니다.') from None


def exact(values):
    values=[Decimal(str(v)) for v in values]
    with localcontext() as c:
        c.prec=max(40,sum(len(v.as_tuple().digits)+abs(v.as_tuple().exponent) for v in values)+8)
        return format(sum(values,Decimal(0)),'f')


def money(value):
    if value is None or value=='':return '미확인'
    raw=f'{Decimal(value):,f}'
    if '.' in raw:raw=raw.rstrip('0').rstrip('.')
    return raw+'원'


def fixtures():
    base=dict(id='sale-a',line='1',company_id='A',company='합성 우리 업체 A',customer_id='c1',customer='합성 한빛유통',business='000-00-00001',day='2026-11-12',name='합성 종이컵',specification='6.5온스',quantity='65',unit='박스',price='14000',final='900000',tax='excluded',note='당시 수기 최종금액 보존',state='confirmed',warning='')
    return [base,
        dict(base,line='2',name='합성 소주컵',specification='소형',quantity='2',price='1000',final='2000',tax='included',note='품목별 비고 보존'),
        dict(base,id='sale-b',day='2026-11-18',quantity='10',price='15000',final='150000',note='별도 판매 기록'),
        dict(base,id='sale-cancel',state='cancelled',final='999999',warning='취소 · 소계 제외'),
        dict(base,id='sale-undated',day='',state='draft',quantity='확인 필요',price='',final='',warning='판매일 미확인 · 기간 포함 여부 미확정'),
        dict(base,id='sale-draft',state='draft',quantity='미정',price='',final='',warning='검수 사본 · 소계 제외'),
        dict(base,id='sale-other-company',company_id='B',company='합성 우리 업체 B',final='500000',note='다른 업체 · 합치지 않음'),
        dict(base,id='sale-same-name',customer_id='c2',business='000-00-00002',final='70000',note='동명 다른 거래처'),
        dict(base,id='sale-zero',customer_id='c3',customer='합성 새봄상사',business='',final='0',tax='unknown',warning='원출고 변경 · 당시 확정값 유지'),
        dict(base,id='sale-outside',day='2026-12-01',final='123456'),
    ]


def collect(source,spec):
    spec.validate();groups={}
    for original in source:
        if spec.company!='all' and original['company_id']!=spec.company:continue
        if spec.query.strip().casefold() not in (original['customer']+' '+original['business']).casefold():continue
        r=deepcopy(original)
        if r['day'] and not spec.start<=r['day']<=spec.end:continue
        k=(r['company_id'],r['customer_id'])
        g=groups.setdefault(k,dict(key=k,company=r['company'],customer=r['customer'],business=r['business'],rows=[],excluded=[],unknown=[],totals={}))
        if not r['day']:g['unknown'].append(r)
        elif r['state']!='confirmed':g['excluded'].append(r)
        else:g['rows'].append(r)
    for g in groups.values():
        g['count']=len({r['id'] for r in g['rows']});g['lines']=len(g['rows'])
        for tax in TAX:
            values=[r['final'] for r in g['rows'] if r['tax']==tax]
            if values:g['totals'][tax]=exact(values)
    return dict(spec=spec,groups=list(groups.values()))


def totals(group):
    return '\n'.join(TAX[k]+': '+money(v) for k,v in group['totals'].items()) or '집계할 확정 판매 없음'


def cells(r):
    return [r['day'] or '미확인',r['name']+'\n'+r['specification'],r['quantity']+' '+r['unit'],money(r['price']),money(r['final'])+'\n'+TAX[r['tax']],r['note']+('\n'+r['warning'] if r['warning'] else '')]


def document(snapshot,group):
    e=lambda v:escape(str(v)).replace('\n','<br>');s=snapshot['spec']
    p=['<h1>거래처별 판매 마감원장 · 검토 시안</h1><p>합성 자료 · 회사 양식 미확정 · 실제 인쇄/저장/팩스 연결 없음</p>',
       '<h2>'+e(group['company'])+' → '+e(group['customer'])+'</h2><p>사업자번호 '+e(group['business'] or '미확인')+'<br>판매일 '+e(s.start)+' ~ '+e(s.end)+f'<br>선택 거래처 1곳 · 확정 판매 {group["count"]}건 / 품목 {group["lines"]}행</p>']
    p.append('<table width="100%" border="1" cellspacing="0" cellpadding="8"><tr>'+''.join('<th>'+e(t)+'</th>' for t in ['판매일','품목·규격','수량','당시 단가','최종 금액·세금','비고'])+'</tr>')
    for r in group['rows']:p.append('<tr>'+''.join('<td'+(' align="right"' if i in (2,3,4) else '')+'>'+e(v)+'</td>' for i,v in enumerate(cells(r)))+'</tr>')
    p.append('</table><p><b>'+e(totals(group))+'</b></p>')
    if not group['rows']:p.append('<p>조회된 확정 판매가 없습니다.</p>')
    p.append(f'<p>검수 사본/취소 제외 {len(group["excluded"])}행 · 날짜 미확인 별도 {len(group["unknown"])}행. 날짜 미확인은 선택 기간 포함 여부를 추정하지 않습니다.</p>')
    p.append('<p>입금·이월·미수·잔액은 현재 저장 근거가 없어 계산하지 않습니다. 세액을 추정하지 않으며 세금 구분 소계를 합치지 않습니다. 현재 단가로 과거 최종금액을 다시 계산하지 않습니다.</p>')
    return ''.join(p)
