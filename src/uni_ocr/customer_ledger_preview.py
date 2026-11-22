"""Literal selected-customer preview. Never prints, exports or transmits."""
from monthly_closing_preview import money,text
from uni_data.shipment_calculation import TAX
from customer_ledger_data import selected
from closing_data import check_stop

HEADERS=['판매일','품목 · 규격','수량','당시 단가','최종 금액 · 세금','비고 · 확인 사유']


def parties(g):return ' / '.join(g['companies'])+' → '+' / '.join(g['customers'])


def totals(g):return '\n'.join(TAX[k]+': '+money(v) for k,v in g['totals'].items()) or '집계할 확정 판매 없음'


def cells(r,*,exception=False):
    note=r['note']
    if exception:note+='\n'+('판매일 미확인 · 기간 포함 여부 미확정' if not r['day'] else '취소 · 소계 제외' if r['state']=='cancelled' else '검수 사본 · 소계 제외')
    if r['warning']:note+='\n'+r['warning']
    return [r['day'] or '미확인',(r['name'] or '품목 미확인')+'\n'+r['specification'],(r['quantity'] or '미확인')+' '+r['unit'],money(r['unit_price']),money(r['final'])+'\n'+TAX[r['tax']],note.strip()]


def document(snapshot,key,stop=None):
    g=selected(snapshot,key);s=snapshot['spec']
    p=['<h1>거래처별 판매 마감원장 · 사내 검토용</h1><p>회사 양식 미확정 · 실제 인쇄/파일 저장/팩스 미연결</p>',
       '<h2>'+text(parties(g))+'</h2><p>'+text(' / '.join(g['businesses']))+'<br>판매일 '+text(s.start+' ~ '+s.end)+f'<br>선택 거래처 1곳 · 확정 판매 {g["count"]}건 / 품목 {g["lines"]}행<br>조회 시각 '+text(snapshot['created_at'])+'</p>',
       '<table width="100%" border="1" cellspacing="0" cellpadding="8"><tr>'+''.join('<th>'+text(h)+'</th>' for h in HEADERS)+'</tr>']
    variants=any(len(g[f])>1 for f in ('companies','customers','businesses'))
    for r in g['rows']:
        check_stop(stop);v=cells(r)
        if variants:v[-1]+='\n당시 '+r['company']+' / '+r['customer']+' / '+(r['customer_business'] or '사업자번호 미확인')
        p.append('<tr>'+''.join('<td'+(' align="right"' if i in (2,3,4) else '')+'>'+text(c)+'</td>' for i,c in enumerate(v))+'</tr>')
    if not g['rows']:p.append('<tr><td colspan="6">조회된 확정 판매가 없습니다.</td></tr>')
    p.extend(['</table><p><b>'+text(totals(g))+'</b></p>',f'<p>검수 사본·취소 제외 {len(g["excluded"])}행 / 날짜 미확인 별도 {len(g["unknown"])}행 · 기간 포함 여부를 추정하지 않습니다.</p>',
        '<p>입금·이월·미수·잔액은 저장 근거가 없어 계산하지 않습니다. 세액을 추정하거나 세금 구분 소계를 합치지 않습니다. 당시 단가·수기 최종금액은 현재 단가로 다시 계산하지 않습니다.</p>'])
    return ''.join(p)
