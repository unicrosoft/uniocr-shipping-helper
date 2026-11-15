"""Synthetic, in-memory UI examples. No production imports, DB or inference engine."""
from copy import deepcopy

DAY = '2026-11-13'
TASKS = ['출고요청서 공유', '물품 및 수량 확인', '배차 접수', '영수증 처리', '전표 마감']


def samples():
    base = dict(status='active',request='2026-11-13', received='2026-11-13', visit='', visit_clock='',
                loading='', unloading='', load_clock='', unload_clock='', arrival='',
                place='충북 음성군 대소읍 대금로 888-8', destination='미정', urgent=False,
                tasks=['done', 'pending', 'pending', 'pending', 'pending'], delivered=False,
                delivery_at='', complete=False, proof=False, prep='', prep_clock='',
                vehicle='1톤 카고 · 용차', cargo='확인 필요', boxes='자동 합산 보류',
                pallet='출고 여부 미확인 · 수량 미확인', weight='미기재',
                special='특이사항 미기재', items=[], held=(), signals='일정 확인 필요',
                delivery_member=False, closing_member=False, schedule_member=False)
    entries = [
        dict(id='a', customer='가온 패키지', loading=DAY, unloading=DAY, load_clock='09:00',
             arrival='15:00까지 도착', destination='서울 성동구 성수이로 100 · 합성 창고',
             urgent=True, prep=DAY, prep_clock='07:00', cargo='종이컵류', boxes='200 박스',
             pallet='없음 · 사용자 확인값', special='상차 09:00, 하차 15:00까지 도착\n수작업 하차 / 1톤 카고\n도착 30분 전 연락\n파레트 전표 전달 필요',
             items=[('6.5온스 종이컵', '1000개입', '120', '박스', '무지'), ('10온스 종이컵', '1000개입', '80', '박스', '기성')],
             signals='★ 긴급 · 배차 권장시각 경과', delivery_member=True),
        dict(id='b', customer='누리 상조', loading=DAY, unloading='2026-11-14', load_clock='16:00',
             arrival='오전 중', place='충북 음성 신내로 64-14', destination='전남 나주시 · 합성 물류센터',
             vehicle='5톤 윙바디 · 용차', prep=DAY, prep_clock='11:00', cargo='상조용품', boxes='40 박스',
             pallet='있음 · 실제 수량 미확인 / 요청문 참고 AJ 2p', special='익일 오전 중 하차\n지게차 상하차 / 파레트 전표 회수 필요\n상차 전 담당자 연락',
             items=[('상조용품 세트', '합성 규격', '40', '박스', '샘플 1세트 동봉')],
             signals='오후 상차 · 익일 하차', closing_member=True),
        dict(id='c', customer='다온 유통', visit=DAY, visit_clock='10:00~11:00', place='충북 음성군 대소읍 대금로 888-8',
             cargo='종이컵류', boxes='12 박스', pallet='없음 · 사용자 확인값',
             tasks=['done', 'pending', 'na', 'pending', 'pending'], vehicle='방문출고 · 배차 대상 제외',
             special='방문 10:00~11:00 사이 수령\n도착 전 연락', items=[('종이컵', '합성 규격', '12', '박스', '')],
             signals='방문출고 · 수량 확인 대기', delivery_member=True),
        dict(id='d', customer='한빛 물류', loading='2026-11-12', unloading=DAY, load_clock='16:00',
             arrival='11:00 도착', destination='경기 평택시 · 합성 물류센터',
             delivered=True, delivery_at='2026-11-13 11:06', proof=True, urgent=True, cargo='혼합 · 종이컵류 / 상조용품', boxes='80 박스',
             prep=DAY, prep_clock='09:00', pallet='있음 · 실제 수량 미확인 / 요청문 참고 AJ 4p', tasks=['done', 'done', 'pending', 'pending', 'pending'],
             special='파레트 전표\n도착 전 담당자 연락\n상조용품은 별도 구역 하차',
             items=[('종이컵', '합성 규격', '60', '박스', ''), ('상조용품', '합성 규격', '20', '박스', '별도 하차')],
             signals='증빙 확인 필요 · 배차 시각 경과', closing_member=True),
        dict(id='e', status='completed',customer='온유 상사', loading=DAY, unloading=DAY, load_clock='11:00',
             arrival='16:00까지', destination='충북 청주시 · 합성 창고', delivered=True,
             delivery_at='2026-11-13 16:02', complete=True, cargo='종이컵류', boxes='24 박스',
             pallet='없음 · 사용자 확인값', tasks=['done']*5,
             special='요청 조건 없음 (합성 예시)', items=[('종이컵', '합성 규격', '24', '박스', '')], signals='필요 업무 모두 완료'),
        dict(id='f', customer='미래 출고 예시', loading='2026-11-24', unloading='2026-11-25',
             load_clock='16:00', destination='경남 김해시 · 합성 창고', prep='2026-11-24', prep_clock='11:00',
             cargo='종이컵류', boxes='60 박스', special='11/13 접수, 실제 일정은 11/24~25', signals='접수일만 선택일 · 일정에서 제외'),
        dict(id='g', customer='일정 미확정 예시', cargo='확인 필요', place='',
             special='파레트 전표 (일부 글자 인식 불확실)\n수량 원문 재확인 필요',
             items=[('품목 미확인', '', '2+?', '박스', '원문 확인'), ('종이컵', '', '1', '묶음', '')],
             schedule_member=True, held=('loading',), signals='상하차일 미정 · 원문 확인 필요'),
        dict(id='h', customer='배차 준비 예시', loading='2026-11-14', unloading='2026-11-14',
             load_clock='11:00', arrival='15:00 도착', destination='경기 화성시 · 합성 창고',
             prep=DAY, prep_clock='16:00', cargo='종이컵류', boxes='30 박스',
             special='선택일은 배차 준비만 해당\n원래 일정은 11/14', signals='오늘 16:00경 배차 권장 · 마감 아님', closing_member=True),
    ]
    # Fixtures are prearranged in the existing loading-day order; no new score engine.
    positions={key:i for i,key in enumerate(('d','c','a','b','h','f','g','e'))}
    return [{**deepcopy(base), **e} for e in sorted(entries,key=lambda e:positions[e['id']])]


def reasons(r, day):
    fields = [('visit', '방문')] if r['visit'] else [('loading', '상차'), ('unloading', '하차')]
    return [caption for field, caption in fields if r[field] == day and field not in r['held']]


def matching(rows, day, scope):
    """UI proposal membership only; this is not a replacement production query."""
    if scope == 'schedule': return [r for r in rows if reasons(r, day)]
    if scope == 'dispatch': return [r for r in rows if r['prep'] == day and not r['visit'] and r['tasks'][2] == 'pending']
    if scope == 'unknown': return [r for r in rows if r['schedule_member'] or r['held'] or not (r['visit'] or r['loading'] or r['unloading'])]
    if scope == 'proof': return [r for r in rows if r['proof']]
    if scope == 'delivery': return [r for r in rows if r['delivery_member']]
    if scope == 'closing': return [r for r in rows if r['closing_member']]
    return list(rows)
