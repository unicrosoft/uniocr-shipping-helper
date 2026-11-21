"""Original approved synthetic values, not a real source file or OCR output."""
from ocr_preview_ui.content import PreviewContent
SOURCE='생산 / 출고요청서\n\n거래처  합성 거래처 A\n\n품목명             규격           수량\n합성 종이컵 A       6.5온스        65박스\n\n출고일  11/19\n\n주의사항\n도착 전 연락\n파레트 전표 전달 필요'
FIELDS=(('거래처', '합성 거래처 A'),
 ('하차지', '선택 원문을 직접 지정'),
 ('상차일', '확인 필요'),
 ('하차일', '미정'),
 ('품목', '합성 종이컵 A'),
 ('수량', '65 박스'))
REASON='연도·일정의 의미는 확인 필요\n출고일 범위로 상차·하차를 임의 확정하지 않음'

def synthetic_content():return PreviewContent(SOURCE,FIELDS,REASON)
