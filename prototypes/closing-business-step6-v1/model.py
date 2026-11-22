"""Detached synthetic report snapshots. This proposal has no persistence."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from html import escape

TAX = {'included': '세금 포함', 'excluded': '세금 별도', 'unknown': '세금 미확인'}


@dataclass(frozen=True)
class Spec:
    start: str = '2026-11-01'
    end: str = '2026-11-30'
    company: str = '전체'
    carrier: str = '전체'
    freight_basis: str = '배차 확정일'
    aj_basis: str = '전표 발송일'
    customer: str = '전체'

    def validate(self):
        if date.fromisoformat(self.start) > date.fromisoformat(self.end):
            raise ValueError('조회 시작일이 종료일보다 늦습니다. 표시 자료는 유지합니다.')
        if self.company not in ('전체', '합성 우리업체 A', '합성 우리업체 B'):
            raise ValueError('우리 업체를 다시 선택해 주세요.')
        if self.carrier not in ('전체', '제이엘', '고쏙'):
            raise ValueError('운송업체를 다시 선택해 주세요.')
        if self.freight_basis not in ('배차 확정일', '상차 예정일', '하차 예정일'):
            raise ValueError('운송비 날짜 기준을 확인해 주세요.')
        if self.aj_basis not in ('전표 발송일', '실제 이동일'):
            raise ValueError('AJ 날짜 기준을 확인해 주세요.')
        if self.customer not in ('전체','합성 한빛유통','합성 새봄상사','합성 바른유통'):
            raise ValueError('판매 거래처를 다시 선택해 주세요.')


def fixtures():
    """All parties, amounts and IDs are invented, not copied from business data."""
    sales = []
    for i in range(6):
        sales.append(dict(id=f's-{i}', company='합성 우리업체 A' if i < 5 else '합성 우리업체 B',
            customer=('합성 한빛유통', '합성 새봄상사', '합성 바른유통')[i % 3],
            day=f'2026-11-{12+i:02}', state=('confirmed', 'confirmed', 'draft', 'cancelled', 'confirmed', 'confirmed')[i],
            item='합성 종이컵', boxes=100+i*20, price='20000', final=str(2000000+i*400000),
            tax=('included', 'excluded', 'unknown', 'included', 'unknown', 'included')[i],
            revision=i+1, manual=i==1, stale=i==4))
    freight = [dict(id=f'f-{i}', company='합성 우리업체 A', customer='합성 한빛유통' if i==0 else '합성 새봄상사',
        carrier='제이엘' if i%2==0 else '고쏙', confirmed='2026-11-16', loading='2026-11-17', unloading='2026-11-18',
        fare=value, payment='착불' if i%2==0 else '선불', vehicle='5톤 카고', revision=i+1,
        warning='확정 후 운송 조건 변경' if i==1 else '확정 운임 기록 없음' if value is None else '',
        draft_reference='150000') for i,value in enumerate(('250000','330000',None,'0'))]
    aj = [dict(id=f'aj-{i}', company='합성 우리업체 A', number=f'TEST-AJ-{i+1:03}',
        sent='2026-11-17', actual_day='2026-11-18' if i<2 else '',
        kind='AJ 1100형', direction='출고' if i!=1 else '회수',
        stated=('12','10',None,'4')[i], reviewed=('12','10',None,'4')[i], actual=('12','8',None,'4')[i],
        customer='합성 한빛유통', state='cancelled' if i==3 else 'ready', stale=i==1,
        ocr='1O' if i==2 else '', revision=i+2,
        warning='실제 이동 자료 변경 · 재확인 필요' if i==1 else 'OCR 후보만 있음 · 실제 이동 미확인' if i==2 else '') for i in range(4)]
    return dict(sales=sales, freight=freight, aj=aj)


def amount(raw):
    if raw is None:
        return None
    value=Decimal(raw)
    if not value.is_finite() or value<0:
        raise ValueError('합성 값 확인 필요')
    return value


def money(raw):
    value=amount(raw)
    if value is None:return '미확인'
    formatted=f'{value:,f}'
    if '.' in formatted:formatted=formatted.rstrip('0').rstrip('.')
    return formatted+'원'


def collect(source, spec):
    spec.validate()
    def included(r, day):
        return bool(day) and spec.start<=day<=spec.end and (spec.company=='전체' or r['company']==spec.company)
    fb={'배차 확정일':'confirmed','상차 예정일':'loading','하차 예정일':'unloading'}[spec.freight_basis]
    ab={'전표 발송일':'sent','실제 이동일':'actual_day'}[spec.aj_basis]
    sales=[r for r in source['sales'] if included(r,r['day']) and (spec.customer=='전체' or r['customer']==spec.customer)]
    freight=[r for r in source['freight'] if included(r,r[fb]) and (spec.carrier=='전체' or r['carrier']==spec.carrier)]
    aj=[r for r in source['aj'] if included(r,r[ab])]
    # Undated records stay visible as an explicit separate exception list.
    aj_undated=[r for r in source['aj'] if not r[ab] and (spec.company=='전체' or r['company']==spec.company)]
    return deepcopy(dict(spec=spec, sales=sales, freight=freight, aj=aj, aj_undated=aj_undated,
        at=datetime.now().astimezone().isoformat(timespec='seconds')))


def sales_groups(snapshot):
    groups={}
    for r in snapshot['sales']:
        if r['state']!='confirmed':
            continue
        key=(r['company'],r['tax'])
        groups[key]=groups.get(key,Decimal(0))+amount(r['final'])
    return groups


def freight_groups(snapshot):
    groups={}
    for r in snapshot['freight']:
        if r['fare'] is not None:
            key=(r['company'],r['carrier'])
            groups[key]=groups.get(key,Decimal(0))+amount(r['fare'])
    return groups


def customer_groups(snapshot):
    groups={}
    for r in snapshot['sales']:
        if r['state']!='confirmed':continue
        key=(r['company'],r['customer'],r['tax'])
        groups[key]=groups.get(key,Decimal(0))+amount(r['final'])
    return groups


def aj_groups(snapshot):
    """Only synthetic current actual confirmations; never OCR/review quantities."""
    groups={}
    for r in snapshot['aj']:
        if r['state']=='cancelled' or r['stale'] or r['actual'] is None:
            continue
        key=(r['company'],r['kind'],r['direction'])
        groups[key]=groups.get(key,Decimal(0))+amount(r['actual'])
    return groups


def document(snapshot, sections):
    """Internal review HTML only; no company form or physical printer contract."""
    s=snapshot['spec']; e=lambda v:escape(str(v))
    parts=['<h1>월간 검토 자료</h1>',
        '<p>사내 검토용 · 합성 시제품 · 회사 양식 미확정 · 실제 인쇄 연결 안 됨</p>',
        f'<p>기간 {e(s.start)} ~ {e(s.end)} / 우리 업체 {e(s.company)} / 생성 {e(snapshot["at"])}</p>']
    configs={
        'sales':(f'판매 확정 내역 · 판매일 기준 / 거래처 {s.customer}', ['우리 업체','판매일','거래처','품목','박스','당시 단가','최종 금액','세금','상태'],
            [(r['company'],r['day'],r['customer'],r['item'],r['boxes'],money(r['price']),money(r['final']),TAX[r['tax']],{'confirmed':'판매 확정','draft':'검수 사본 · 합계 제외','cancelled':'취소 · 합계 제외'}[r['state']]) for r in snapshot['sales']],customer_groups(snapshot)),
        'freight':(f'저장된 확정 운임 · {s.freight_basis} / {s.carrier}', ['우리 업체','거래처','운송업체','상차 예정','확정 운임','결제 조건','확인 사유'],
            [(r['company'],r['customer'],r['carrier'],r['loading'],money(r['fare']),r['payment'],r['warning']) for r in snapshot['freight']],freight_groups(snapshot)),
        'aj':(f'AJ 전표·실제 이동 · {s.aj_basis}', ['우리 업체','전표','유형','방향','기재 수량','검수 수량','실제 수량','확인 사유'],
            [(r['company'],r['number'],r['kind'],r['direction'],r['stated'] or '미확인',r['reviewed'] or '미확인',r['actual'] or '미확인',r['warning'] or ('취소' if r['state']=='cancelled' else '유효한 실제 이동 확인')) for r in snapshot['aj']],aj_groups(snapshot))}
    for section in sections:
        title,headers,rows,groups=configs[section]
        parts.append('<h2>'+e(title)+'</h2><table border="1" cellpadding="8" cellspacing="0"><tr>'+''.join('<th>'+e(v)+'</th>' for v in headers)+'</tr>')
        parts.extend('<tr>'+''.join('<td>'+e(v)+'</td>' for v in row)+'</tr>' for row in rows)
        parts.append('</table>')
        parts.extend('<p>'+e(' / '.join(TAX.get(v,v) for v in key))+': '+e(f'{value:,}')+('판' if section=='aj' else '원')+'</p>' for key,value in groups.items())
        if not rows:parts.append('<p>조회된 내용이 없습니다.</p>')
    parts.append('<p>판매 사본·취소는 판매 합계 제외 / 참고 운임·없는 운임은 운임 합계 제외 / AJ 취소·변경 후 미재확인·OCR 후보는 실제 이동 소계 제외. 수량은 유형·방향별이며 차감 잔량이 아닙니다.</p>')
    if 'aj' in sections:
        parts.append(f'<p>AJ 선택 날짜 기준 미확인 {len(snapshot["aj_undated"])}건: 기간 포함 여부 미확정, 별도 확인 목록에서 확인.</p>')
    parts.append('<p>입금·청구·지급·정산 완료 또는 파레트 전표 마감 완료를 뜻하지 않습니다. 미리보기는 현재 페이지가 아닌 조회 조건 전체를 고정한 자료입니다.</p>')
    return ''.join(parts)
