"""Display fixtures only. No product imports, persistence or business calculations."""
from datetime import date

TODAY = date(2026, 11, 19)
NAVIGATION = ('홈', '출고', '문서 인식', '파레트', '마감·정산', '일정·업무', '기준정보')
DETAIL_TABS = ('개요', '품목·금액', '배차', '증빙', '업무 처리', '변경 이력')
SHIPMENTS = [
    dict(customer='합성 거래처 A', place='사천 물류센터', day=date(2026, 10, 29), time='09:00', cargo='종이컵류', quantity='파레트 1개 + 25박스 (총 65박스)', state='완료', urgent=False),
    dict(customer='합성 거래처 B', place='서울 성수 창고', day=date(2026, 11, 2), time='10:30', cargo='상조용품', quantity='총 24박스', state='완료', urgent=False),
    dict(customer='합성 거래처 C', place='경기 남부센터', day=date(2026, 11, 12), time='13:00', cargo='종이컵류', quantity='파레트 2개 (총 144박스)', state='증빙 확인 필요', urgent=False),
    dict(customer='합성 거래처 A', place='사천 물류센터', day=TODAY, time='09:00', cargo='종이컵류', quantity='파레트 1개 + 25박스 (총 65박스)', state='배차 확인', urgent=True),
    dict(customer='합성 거래처 D', place='음성 방문 수령', day=TODAY, time='10:00~11:00', cargo='종이컵류', quantity='총 12박스', state='방문출고', urgent=False),
    dict(customer='합성 거래처 E', place='청주 납품지', day=TODAY, time='11:30', cargo='종이컵류', quantity='파레트 3개 (총 216박스)', state='상차 예정', urgent=False),
    dict(customer='합성 거래처 B', place='서울 성수 창고', day=TODAY, time='14:00', cargo='상조용품', quantity='총 40박스', state='증빙 확인 필요', urgent=False),
    dict(customer='합성 거래처 F', place='경기 동부센터', day=TODAY, time='16:00', cargo='혼합 · 확인 필요', quantity='총 84박스', state='배차 확인', urgent=False),
    dict(customer='합성 거래처 G', place='대전 납품지', day=date(2026, 11, 24), time='11:00', cargo='종이컵류', quantity='파레트 4개 (총 288박스)', state='상차 예정', urgent=False),
    dict(customer='합성 거래처 H', place='전주 물류센터', day=date(2026, 11, 25), time='16:00', cargo='종이컵류', quantity='파레트 2개 (총 144박스)', state='배차 확인', urgent=False),
]
SHIPMENTS += [dict(customer=f'합성 거래처 {i:02d}',place='합성 납품지',day=date(2026,11,i),time='시간 미정',cargo='종이컵류',quantity='총 24박스',state='상차 예정',urgent=False) for i in range(3,29) if i not in (12,19,24,25)]
SHIPMENTS.sort(key=lambda r:(r['day'],r['time']))
EXAMPLE_SHIPMENT = next(i for i,r in enumerate(SHIPMENTS) if r['customer']=='합성 거래처 A' and r['day']==TODAY)
EVENTS = ('미수금 확인 및 보고', '거래처 확인 전화', '월말 세금계산서 확인', '대한항공 역발행 확인', '정기 점검', '합성 회의')
TASKS = ('오늘 출고 요청서 확인', '누락 증빙 요청', '거래처 연락처 확인', '이번 달 마감 자료 검토')
