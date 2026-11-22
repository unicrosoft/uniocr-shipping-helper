"""Literal internal review documents. No printer, file export or settlement."""
from decimal import Decimal,InvalidOperation
from html import escape
from monthly_closing_data import TAX,STATES,FREIGHT_BASES,AJ_BASES

CARRIERS={'all':'전체','jl':'제이엘','gosok':'고쏙'}
TITLES={'sales':'판매 월간','freight':'저장된 확정 운임','aj':'AJ 전표·실제 이동'}
HEADERS={'sales':['판매일','거래처 / 우리 업체','품목 / 규격','수량','당시 단가','최종 금액 / 세금','기록 상태'],
    'freight':['거래처 / 우리 업체','운송업체 / 결제','확정 운임','확인 상태'],
    'aj':['전표 / 유형','방향','기재 / 검수 수량','실제 수량','확인 상태']}


def text(value):return escape(str(value if value is not None else '')).replace('\n','<br>')


def money(value):
    if value is None or value=='':return '미확인'
    try:
        parsed=Decimal(value)
        if not parsed.is_finite() or parsed<0:raise ValueError()
    except (InvalidOperation,TypeError,ValueError):return str(value)+' · 확인 필요'
    raw=format(parsed,',f')
    if '.' in raw:raw=raw.rstrip('0').rstrip('.')
    return raw+'원'


def cells(kind,r):
    if kind=='sales':
        state=STATES[r['state']]+(' · 합계 제외' if r['state']!='confirmed' else '')
        return [r['day'] or '미확인',r['customer']+'\n'+r['company'],(r['name'] or '품목 미확인')+'\n'+r['specification'],
            (r['quantity'] or '미확인')+' '+r['unit'],money(r['unit_price']),money(r['final'])+' / '+TAX[r['tax']],state+(' · '+r['warning'] if r['warning'] else '')]
    if kind=='freight':
        source_state={'active':'진행 중','completed':'완료','cancelled':'취소'}.get(r['status'],'상태 확인 필요')
        return [('★ ' if r['urgent'] else '')+r['customer']+'\n'+r['company'],CARRIERS[r['carrier']]+' / '+((r['confirmation'] or {}).get('payment') or '미입력'),money(r['fare']),
            '원출고 '+source_state+'\n'+('\n'.join(r['warnings']) or '저장된 확정 운임')]
    return [r['number']+'\n'+r['kind'],r['direction'],(r['stated'] or '미확인')+' / '+(r['reviewed'] or '미확인'),
        (r['actual']+'판') if r['actual'] else '미확인',STATES[r['state']]+(' · 실제 소계 포함' if r['actual_valid'] else ' · 실제 소계 제외')+'\n'+' / '.join(r['warnings'])]


def totals(snapshot,kind):
    groups=snapshot['totals'][kind];lines=[]
    for g in groups:
        parts=list(g['labels']);keys=g['keys']
        if kind=='sales':parts.append(TAX[keys[2]])
        elif kind=='freight':parts.append(CARRIERS[keys[1]])
        else:parts.extend(keys[1:])
        lines.append(' · '.join(parts)+': '+(g['amount']+'판' if kind=='aj' else money(g['amount'])))
    if not lines:lines=['합산할 확인값 없음 · 미확인을 0으로 채우지 않습니다.']
    rows=snapshot[kind]
    if kind=='sales':count=sum(r['state']!='confirmed' for r in rows);unit='품목 행'
    elif kind=='freight':count=sum(r['fare'] is None for r in rows);unit='출고'
    else:count=sum(not r['actual_valid'] for r in rows);unit='전표'
    lines.append(f'소계 제외 {count}{unit} · 날짜 기준 미확인 별도 {len(snapshot["unknown"][kind])}{unit}')
    return '\n'.join(lines)


def scope_caption(snapshot,sections):
    s=snapshot['spec'];labels=snapshot['companies'];customers=snapshot['customers']
    parts=[s.start+' ~ '+s.end,'우리 업체: '+labels.get(s.company,'전체 회사')]
    if 'sales' in sections:parts.append('판매일 / 판매 거래처: '+customers.get(s.customer,'전체'))
    if 'freight' in sections:parts.append('운송비: '+FREIGHT_BASES[s.freight_basis]+' / '+CARRIERS[s.carrier])
    if 'aj' in sections:parts.append('AJ: '+AJ_BASES[s.aj_basis])
    return '\n'.join(parts)


def _table(rows,headers):
    parts=['<table border="1" cellpadding="8" cellspacing="0" width="100%"><thead><tr>'+''.join('<th>'+text(h)+'</th>' for h in headers)+'</tr></thead><tbody>']
    parts.extend('<tr>'+''.join('<td>'+text(c)+'</td>' for c in row)+'</tr>' for row in rows)
    if not rows:parts.append('<tr><td colspan="'+str(len(headers))+'">조회된 내용이 없습니다.</td></tr>')
    parts.append('</tbody></table>');return ''.join(parts)


def document(snapshot,sections,stop=None):
    from closing_data import check_stop
    parts=['<h1>월간 검토 자료</h1><p><b>사내 검토용 · 회사 양식 미확정 · 실제 인쇄/파일 저장 미연결</b></p>',
        '<p>'+text(scope_caption(snapshot,sections))+'</p><p>조회 시각 '+text(snapshot['created_at'])+' · 조건 전체 / 현재 100건 페이지와 구분</p>']
    for kind in sections:
        if kind not in TITLES:raise ValueError('Unknown internal report')
        check_stop(stop);parts.append('<h2>'+text(TITLES[kind])+'</h2>')
        rendered=[]
        for row in snapshot[kind]:check_stop(stop);rendered.append(cells(kind,row))
        parts.append(_table(rendered,HEADERS[kind]));parts.append('<p><b>'+text(totals(snapshot,kind))+'</b></p>')
        unknown=snapshot['unknown'][kind]
        parts.append('<h3>날짜 기준 미확인 · 기간 포함 여부 별도 확인 ('+str(len(unknown))+'행)</h3>')
        parts.append(_table([cells(kind,r) for r in unknown],HEADERS[kind]))
    parts.append('<p>판매 사본·취소 / 없는 운임·참고 운임 / AJ 취소·변경 후 재확인 전 수량·OCR 후보는 해당 소계에서 제외합니다. 확정 판매 당시 값과 수기 금액은 현재 단가로 바꾸지 않습니다.</p>'
        '<p>판매 금액·확정 운임은 입금·청구·지급·정산 완료가 아닙니다. AJ 유형·방향별 실제 수량은 KPP 잔량이나 전표 마감 완료가 아닙니다.</p>')
    return ''.join(parts)


def evidence_document(kind,data):
    parts=['<h2>'+text(TITLES[kind])+' · 저장 근거</h2>']
    if kind=='freight':
        from closing_preview import detail_body
        from closing_data import ReportSpec
        r=data['row'];return detail_body(r,data['detail'],ReportSpec(r['carrier']))
    r=data['record'];v=r['value'] if kind=='sales' else r
    parts.append('<p>저장 이력 '+str(r['revision'])+'회 · '+text(STATES[v['state']])+'</p>')
    if kind=='sales':
        p=v['parties'];parts.append('<p>'+text(p['company_name']+' / '+p['customer_name'])+'<br>판매일 '+text(v['day'] or '미정')+'</p>')
        parts.append(_table([(l['name'],l['specification'],l['quantity']+' '+l['unit'],money(l['unit_price']),money(l['manual_amount']),money(l['final']),TAX[l['tax']],l['note']) for l in v['lines']],['품목','규격','수량','당시 단가','수기 금액','최종 금액','세금','비고']))
        parts.append('<p>메모: '+text(v['memo'])+'</p>')
    else:
        f=v['fields'];parts.append('<p>'+text(f['number']+' / '+f['pallet_type']+' / '+f['direction'])+'<br>'+text(f['sender']+' → '+f['destination'])+'</p>')
        for warning in data.get('warnings',[]):parts.append('<p><b>확인 필요: '+text(warning)+'</b></p>')
        parts.append('<p>기재 수량 '+text(f['quantity'] or '미확인')+' / 발송일 '+text(f['sent_day'] or '미확인')+'</p>')
        for key,title in (('review','기재 수량 검수'),('actual','실제 이동 확인')):
            entry=v[key]
            parts.append('<p>'+title+': '+text(entry['quantity'] if entry else '미확인')+('<br>'+text(entry['at']+' / '+entry['day']+' / '+entry['note']) if entry else '')+'</p>')
        parts.append('<p>첨부: '+text(' / '.join(f['name'] for f in data['files']) or '없음')+'</p>')
        current_source=data.get('source')
        source=current_source or (v.get('actual') or v.get('review') or {}).get('basis',{}).get('source') or {}
        ocr=source.get('proof_ocr') or {}
        fields=(ocr.get('comparison') or {}).get('fields',[])
        parts.append('<h3>'+('현재 전표의 연결 당시' if current_source else '이전 확인 당시')+' 보관 OCR 후보 · 실제 수량 아님</h3>')
        for field in fields:
            if field.get('field','').startswith('파레트 '):
                page=field.get('page');location=str(page+1)+'쪽' if type(page)is int and page>=0 else '쪽 미확인'
                parts.append('<p>'+text(field['field']+': '+field.get('actual',''))+'<br>'+text(location+' / '+field.get('source','')+' / '+field.get('reason',''))+'</p>')
        if not fields:parts.append('<p>보관된 OCR 후보 없음 · 수량을 추정하지 않습니다.</p>')
    parts.append('<h3>보존된 변경 이력</h3>')
    for h in data['history']:
        payload=h.get('value') or h.get('payload') or {}
        parts.append('<p>'+text(h['at']+' / '+h['action'])+'<br>사유: '+text(payload.get('reason','') or '별도 사유 없음')+'</p>')
    return ''.join(parts)
