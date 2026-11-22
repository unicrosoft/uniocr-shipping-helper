"""Annual review proposal, synthetic memory only. No product/storage imports."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from html import escape

KINDS={'sales':'판매', 'freight':'확정 운임', 'aj':'AJ 실제 수량'}
TAX={'included':'세금 포함','excluded':'세금 별도','unknown':'세금 미확인'}
BASES={'sales':{'day':'판매일'},'freight':{'confirmed':'배차 확정일','loading':'상차 예정일','unloading':'하차 예정일'},'aj':{'sent':'전표 발송일','actual_day':'실제 이동일'}}


@dataclass(frozen=True)
class Spec:
    year:int=2026
    company:str='all'
    kind:str='sales'
    basis:str='day'

    def validate(self):
        if type(self.year) is not int or not 1<=self.year<=9999 or self.kind not in KINDS or self.basis not in BASES[self.kind]:
            raise ValueError('연도와 자료별 날짜 기준을 확인해 주세요. 표시 자료는 유지합니다.')

    @property
    def start(self):return date(self.year,1,1).isoformat()

    @property
    def end(self):return date(self.year,12,31).isoformat()


def exact(values):
    values=[Decimal(str(v)) for v in values]
    with localcontext() as c:
        c.prec=max(40,sum(len(v.as_tuple().digits)+abs(v.as_tuple().exponent) for v in values)+8)
        return format(sum(values,Decimal(0)),'f')


def display(value,kind):
    if value is None:return '자료 없음'
    s=f'{Decimal(value):,f}'
    if '.' in s:s=s.rstrip('0').rstrip('.')
    return s+('판' if kind=='aj' else '원')


def fixtures():
    rows=[]
    for m in range(1,13):
        for n,tax in enumerate(('excluded','included')):
            rows.append(dict(kind='sales',id=f'sale-{m}-{n}',line='1',company='A',company_name='합성 우리 업체 A',customer='c1',customer_name='합성 한빛유통',tax=tax,
                day=f'2026-{m:02}-15',name='합성 종이컵',customer_number='000-00-00001',quantity='60',unit='박스',price='20000',value=str(1200000+m*1000+n*2000),manual=True,valid=True,warning='당시 수기 최종금액 보존',state='판매 확정'))
        for n,carrier in enumerate(('제이엘','고쏙')):
            rows.append(dict(kind='freight',id=f'fare-{m}-{n}',company='A',company_name='합성 우리 업체 A',carrier=carrier,confirmed=f'2026-{m:02}-16',loading=f'2026-{m:02}-17',unloading=f'2026-{m:02}-18',value=str(180000+n*20000),valid=True,warning='원출고 취소 · 운임 자동 취소 아님' if m==3 and n==1 else '',state='저장된 확정 운임'))
        for n,direction in enumerate(('출고','회수')):
            rows.append(dict(kind='aj',id=f'aj-{m}-{n}',company='A',company_name='합성 우리 업체 A',pallet='AJ 1100형',direction=direction,sent=f'2026-{m:02}-17',actual_day=f'2026-{m:02}-18',stated='12',reviewed='12',value=str(12-n*4),valid=True,warning='검수량과 실제량 다름 · 근거 최신' if n else '',state='실제 이동 확인'))
    rows.extend([
        dict(rows[0],line='2',name='합성 소주컵',value='10000'),
        dict(rows[0],id='sale-cancel',value='900000',valid=False,state='취소',warning='소계 제외'),
        dict(rows[0],id='sale-other-company',company='B',company_name='합성 우리 업체 B',value='500000'),
        dict(rows[0],id='sale-same-name-other-id',customer='c2',customer_number='000-00-00002',value='70000'),
        dict(rows[0],id='sale-unknown-tax',tax='unknown',value='123000'),
        dict(rows[0],id='sale-unknown-date',day='',value='80000',valid=False,state='검수 사본',warning='판매일 미확인 · 연도 포함 여부 미확정'),
        dict(rows[0],id='sale-outside',day='2025-12-31',value='99999'),
        dict(rows[2],id='fare-zero',value='0'),
        dict(rows[2],id='fare-missing',value=None,valid=False,warning='확정 운임 기록 없음'),
        dict(rows[2],id='fare-undated',confirmed='',value='160000',warning='확정일 미확인'),
        dict(rows[4],id='aj-stale',value='4',valid=False,warning='자료 변경 · 실제 이동 재확인 필요'),
        dict(rows[4],id='aj-candidate',value=None,valid=False,stated='1O',reviewed='',actual_day='',state='검수 사본',warning='OCR 후보 1O (영문 O) · 실제 이동 미확인'),
        dict(rows[4],id='aj-other-kind',pallet='AJ 1200형',value='3'),
    ])
    return rows


def group_key(r):
    if r['kind']=='sales':return (r['company'],r['customer'],r['tax'])
    if r['kind']=='freight':return (r['company'],r['carrier'])
    return (r['company'],r['pallet'],r['direction'])


def group_label(r):
    if r['kind']=='sales':return f'{r["customer_name"]} · {TAX[r["tax"]]}'
    if r['kind']=='freight':return r['carrier']
    return r['pallet']+' · '+r['direction']


def collect(source,spec):
    spec.validate();dated=[];unknown=[];groups={}
    for original in source:
        if original['kind']!=spec.kind or (spec.company!='all' and original['company']!=spec.company):continue
        r=deepcopy(original);raw=r.get(spec.basis,'')
        try:valid_day=isinstance(raw,str) and date.fromisoformat(raw).isoformat()==raw
        except ValueError:valid_day=False
        if not valid_day:unknown.append(r);continue
        if not spec.start<=raw<=spec.end:continue
        r['month']=int(raw[5:7]);dated.append(r);key=group_key(r)
        g=groups.setdefault(key,dict(key=key,company=r['company_name'],label=group_label(r),customer_number=r.get('customer_number',''),rows=[],months=[]))
        g['rows'].append(r)
    for g in groups.values():
        for m in range(1,13):
            rows=[r for r in g['rows'] if r['month']==m];included=[r for r in rows if r['valid'] and r['value'] is not None]
            g['months'].append(dict(month=m,rows=rows,sources=len({r['id'] for r in rows}),lines=len(rows),included=len(included),excluded=len(rows)-len(included),amount=exact(r['value'] for r in included) if included else None))
        g['amount']=exact(m['amount'] for m in g['months'] if m['amount'] is not None) if any(m['amount'] is not None for m in g['months']) else None
    return dict(spec=spec,groups=list(groups.values()),dated=dated,unknown=unknown)


def document(snapshot):
    s=snapshot['spec'];e=lambda v:escape(str(v));out=['<h1>연간 마감 · 사내 검토 시안</h1>',f'<p>{s.start} ~ {s.end} / {e(KINDS[s.kind])} / {e(BASES[s.kind][s.basis])}</p>', '<p>합성 메모리 자료 · 제품 미연결 · 실제 인쇄/내보내기 미구현 · 정산 확정 아님</p>']
    for g in snapshot['groups']:
        out.append(f'<h2>{e(g["company"])} / {e(g["label"])} {e(g["customer_number"])}</h2><table width="100%" border="1" cellpadding="8" cellspacing="0"><tr><th align="left">월</th><th align="right">출처 건수</th><th align="right">집계값</th><th align="right">제외 행</th></tr>')
        out.extend(f'<tr><td>{m["month"]}월</td><td align="right">{m["sources"]}</td><td align="right">{e(display(m["amount"],s.kind))}</td><td align="right">{m["excluded"]}</td></tr>' for m in g['months'])
        out.append(f'</table><p>그룹 연간 소계: {e(display(g["amount"],s.kind))}</p>')
    if not snapshot['groups']:out.append('<p>조회된 내용이 없습니다.</p>')
    out.append(f'<h2>선택 기준 날짜 미확인 {len(snapshot["unknown"])}행</h2><p>연도 포함 여부를 추정하지 않고 별도로 확인합니다. 연간 소계 제외.</p>')
    out.extend(f'<p>{e(r["company_name"])} / {e(r.get("name",group_label(r)))} / {e(r.get("state",""))} / {e(r.get("warning","날짜 확인 필요"))}</p>' for r in snapshot['unknown'])
    out.append('<p>판매·운임·AJ를 합치거나 차감하지 않습니다. 세금 미확인 금액은 별도 그룹이며 세액을 추정하지 않습니다. 과거 단가·수기 금액을 현재 단가로 바꾸지 않습니다.</p>')
    return ''.join(out)
