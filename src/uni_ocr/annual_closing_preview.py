"""Literal annual internal review, no printing/export/settlement side effects."""
from annual_closing_data import KINDS,BASES
from monthly_closing_preview import text,money,cells,HEADERS,_table
from closing_data import check_stop


def display(value,kind):
    if value is None:return '합산할 확인값 없음'
    return value+'판' if kind=='aj' else money(value)


def caption(snapshot):
    s=snapshot['spec']
    return f'{s.start} ~ {s.end} / {KINDS[s.kind]} / {BASES[s.kind][s.basis]} / '+snapshot['companies'].get(s.company,'전체 회사')


def document(snapshot,stop=None):
    s=snapshot['spec'];kind=s.kind
    p=['<h1>연간 마감 · 사내 검토 자료</h1><p>회사 양식 미확정 · 실제 인쇄/파일 저장 미연결 · 정산 확정 아님</p>',
       '<p>'+text(caption(snapshot))+'<br>조회 시각 '+text(snapshot['created_at'])+'<br>선택 그룹·선택 월이 아닌 적용 조건 전체</p>']
    for g in snapshot['groups']:
        check_stop(stop);p.append('<h2>'+text(' / '.join(g['companies'])+' / '+' / '.join(g['labels']))+'</h2>')
        p.append(_table([(str(m['month'])+'월',m['sources'],m['lines'],display(m['amount'],kind),m['excluded']) for m in g['months']],['월','출처 건수','품목·자료 행','집계값','합계 제외 행']))
        p.append('<p><b>이 그룹의 연간 소계 '+text(display(g['amount'],kind))+'</b></p>')
    if not snapshot['groups']:p.append('<p>조회된 내용이 없습니다.</p>')
    p.append('<h2>날짜 미확인 별도 '+str(len(snapshot['unknown']))+'행</h2><p>선택 연도에 포함되는지 추정하지 않습니다. 연간 소계 제외.</p>')
    values=[]
    for r in snapshot['unknown']:check_stop(stop);values.append(cells(kind,r))
    p.append(_table(values,HEADERS[kind]))
    p.append('<p>판매는 당시 최종금액·수기값을 보존하며 업체·거래처·세금별로 분리합니다. 저장된 확정 운임은 청구·지급·정산액이 아닙니다. AJ는 기존 유효 실제 확인량만 유형·방향별로 집계하며 잔량 계산이 아닙니다. 사본·취소 판매/없는 운임/오래된 실제 확인·OCR 후보는 해당 소계에서 제외합니다.</p>')
    return ''.join(p)
