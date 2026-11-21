"""Escaped, internal-review HTML only; no company form, printer or file output."""
from html import escape
from closing_data import REPORTS,BASES,PALLETS,total
from jl_dispatch import COMPANIES
from uni_data.jl_storage import history_text


def text(value):return escape(str(value if value is not None else ''))


def money(value):return '미확인' if value is None else f'{value:,}원'


def proof_caption(file):
    return {'pending':'미검수','processing':'OCR 처리 중','ready':'OCR 대조 · 사용자 확인 필요',
            'failed':'OCR 실패 · 원본 확인 필요','cancelled':'OCR 중지 · 원본 확인 필요',
            'stale':'자료 변경 · 재확인 필요','confirmed':'내용 확인됨'}.get(file['state'],'확인 필요')


def schedule(row,prefix):
    raw=row[prefix+'_date']
    return '미정' if not raw else raw+(' · 날짜 확인 필요' if not row[prefix+'_verified'] else '')


def cells(row,spec):
    name=('★ ' if row['urgent'] else '')+(row['customer'] or '거래처 미확인')
    name+=' / '+row.get('company_name',COMPANIES.get(row['shipping_company'],'미지정'))+' / '+{'active':'진행 중','completed':'완료','cancelled':'취소'}.get(row['status'],'상태 확인 필요')
    dates='상 '+schedule(row,'loading')+' / 하 '+schedule(row,'unloading')
    if spec.basis=='confirmed':dates+=' / 배차 확정 기준 '+(row['confirmation_date'] or '미확인')
    if spec.kind=='pallet':
        states=' / '.join(dict.fromkeys(proof_caption(f) for f in row['files'])) or ('전표 대상 아님' if row['pallet']=='no' else '전표 미첨부')
        return [name,dates,PALLETS.get(row['pallet'],'미확인'),f"{len(row['files'])}개 · {states}",row['slip_task']]
    return [name,dates,money(row['fare']),((row['confirmation'] or {}).get('payment') or '미입력'),row['receipt_task']]


def detail_body(row,data,spec):
    parts=[]
    def paragraph(label,value):parts.append('<p><b>'+text(label)+'</b> '+text(value).replace('\n','<br>')+'</p>')
    def heading(value):parts.append('<h3>'+text(value)+'</h3>')
    def candidates(file):
        paragraph('증빙',file['name']+' · '+proof_caption(file))
        if not file['candidates']:paragraph('OCR 후보','읽은 파레트 후보 없음 · 수량을 0으로 채우지 않음')
        for candidate in file['candidates']:
            paragraph(candidate['field']+' [OCR 후보]',candidate['actual'])
            paragraph('원문 근거',f"{candidate['page']+1}쪽 · {candidate['source']} · {candidate['reason']}")
    paragraph('연결 출고',row['customer'] or '거래처 미확인')
    paragraph('상차 예정',f"{schedule(row,'loading')} {row['loading_time']} / {row['loading_place'] or '장소 미확인'}")
    paragraph('하차 예정',f"{schedule(row,'unloading')} {row['unloading_time']} / {row['unloading_place'] or '장소 미확인'}")
    if spec.kind=='pallet':
        paragraph('파레트 출고 여부 [사용자 선택]',PALLETS.get(row['pallet'],'미확인'))
        paragraph('전표 마감 [기존 업무]',row['slip_task'])
        heading('파레트 종류·규격·수량 후보')
        for file in data['files']:candidates(file)
        if not data['files']:paragraph('첨부 전표','없음 · 원문에서 읽은 값을 만들지 않음')
        paragraph('구분','내용 확인·전표 마감은 실제 파레트 이동 수량 확정과 다릅니다. 수량·잔량 합계를 산출하지 않습니다.')
        for reason in row['proof_status'].get('reasons',[]):paragraph('기존 증빙 경고',reason)
    else:
        heading('금액과 운송 조건')
        confirmation=row['confirmation'] or {}
        paragraph('확정 운임 [사용자 저장]',money(row['fare']))
        paragraph('기사 / 차량',confirmation.get('driver','미입력')+' / '+confirmation.get('vehicle','미입력'))
        paragraph('확정 시각 [입력값]',confirmation.get('confirmed_at') or '미입력 · 조회는 기존 배차 완료일 기준을 재사용')
        paragraph('배차 확정 조회 기준일',row['confirmation_date'] or '미확인')
        paragraph('결제 조건',confirmation.get('payment') or '미입력')
        draft=data.get('draft') or {}
        paragraph('생성 초안 참고 운임 [비합산]',draft.get('reference_fare') or '미저장')
        if data.get('manual'):
            paragraph('수기 수정본 참고 운임 [비합산]',data['manual'].get('reference_fare') or '미저장')
            paragraph('수기 수정본 본문 [별도 보관]',data['manual'].get('body') or '본문 없음')
        if row.get('saved_condition'):
            saved=row['saved_condition']
            paragraph('확정 당시 저장된 상차지',saved.get('loading_place') or '미확인')
            paragraph('확정 당시 저장된 하차지',saved.get('unloading_place') or '미확인')
        for warning in [*row['warnings'],*data.get('warnings',[])]:paragraph('확인 필요',warning)
        paragraph('정산 상태','실제 청구·지급·정산 여부의 별도 저장 근거 없음. 선불·착불은 결제 조건입니다.')
    heading('보존된 변경·확인 이력')
    if spec.kind!='pallet':
        paragraph('배차 변경 이력',history_text(data['events']))
        return ''.join(parts)
    for event in sorted(data['events'],key=lambda e:e['at']):
        note=event.get('note','')
        if event.get('payload_json'):
            import json
            try:note=' / '.join(str(k)+': '+str(v) for k,v in json.loads(event['payload_json']).items())
            except (ValueError,AttributeError,TypeError):note='이력 내용 확인 필요'
        paragraph(event['at']+' · '+event['action'],note)
    return ''.join(parts)


def document(snapshot,details_by_id):
    spec=snapshot['spec']
    headings=['출고·회사·상태','상하차 예정일','출고 구분','첨부·내용 확인','전표 마감'] if spec.kind=='pallet' else ['출고·회사·상태','상하차 예정일','확정 운임','결제 조건','배차 접수']
    parts=['<h2>'+text(REPORTS[spec.kind])+'</h2>',
        '<p><b>사내 검토용 · 회사 양식·용지 크기·결재란 미정</b></p>',
        '<p>'+text(BASES[spec.basis]+' '+spec.start+' ~ '+spec.end+' / '+snapshot.get('companies',COMPANIES).get(spec.company,'전체 회사'))+'</p>',
        '<p>'+text('조회 시각 '+snapshot['created_at']+' · 기존 전체 출고 조회와 같이 휴지통은 제외, 완료·취소는 상태를 함께 표시')+'</p>',
        '<p>예정일·배차 확정일을 실제 이동일·청구일·지급일로 바꾸어 해석하지 않습니다.</p>',
        '<table border="1" cellspacing="0" cellpadding="6" width="100%"><thead><tr>'+''.join('<th>'+text(h)+'</th>' for h in headings)+'</tr></thead><tbody>']
    for row in snapshot['rows']:
        parts.append('<tr>'+''.join('<td>'+text(v)+'</td>' for v in cells(row,spec))+'</tr>')
        for warning in (row['proof_status'].get('reasons',[]) if spec.kind=='pallet' else row['warnings']):
            parts.append('<tr><td colspan="5">확인 필요: '+text(warning)+'</td></tr>')
    parts.append('</tbody></table><p><b>'+text(total(snapshot))+'</b></p>')
    if spec.kind=='pallet':
        parts.append('<h3>문서 OCR 후보 · 실제 이동 확정값 아님 · 합산 안 함</h3>')
        for row in snapshot['rows']:
            data=details_by_id[row['id']]
            parts.append('<h4>'+text(row['customer'] or '거래처 미확인')+'</h4>')
            if not data['files']:parts.append('<p>첨부 전표 없음 · 수량 미확인</p>')
            for file in data['files']:
                parts.append('<p>'+text(file['name']+' / '+proof_caption(file))+'</p>')
                if not file['candidates']:parts.append('<p>읽은 파레트 후보 없음 · 수량 미확인</p>')
                for value in file['candidates']:
                    parts.append('<p><b>[OCR 후보] '+text(value['field'])+': '+text(value['actual'])+'</b><br>'+text(f"{value['page']+1}쪽 · {value['source']} · {value['reason']}")+'</p>')
    else:parts.append('<p>참고 운임·수기 본문 금액은 합산하지 않습니다. 저장 금액 합계는 실제 청구액·지급액을 뜻하지 않습니다.</p>')
    parts.append('<p>인쇄·파일 저장은 이번 단계에서 연결하지 않습니다.</p>')
    return ''.join(parts)
