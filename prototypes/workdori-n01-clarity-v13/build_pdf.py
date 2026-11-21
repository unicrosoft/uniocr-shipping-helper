"""Five-page review of only N01, using native Windows captures."""
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-n01-clarity-v13-20261119'
DEST=ROOT/'output/pdf/workdori-n01-clarity-v13-20261119';DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_N01_시간구분_증빙출고일_v1.3_2026-11-19.pdf'
n=json.loads((OUT/'native-result.json').read_text(encoding='utf-8'));s=json.loads((OUT/'scope-result.json').read_text(encoding='utf-8'))
assert n['failed']==s['failed']==0
fonts=ROOT/'prototypes/workdori-readable-light-v12/assets/fonts'
for name,file in (('R','Pretendard-Regular.ttf'),('B','Pretendard-Bold.ttf')):pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
W,H=1920,1260;c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 N01 - 예정 시각 구분 및 증빙 출고일');c.setAuthor('업무돌이 UI 검토')
page=0
def text(value,x,top,size=27,bold=False,color='#182230'):
    c.setFillColor(HexColor(color));c.setFont('B' if bold else 'R',size);c.drawString(x,H-top-size,value)
def para(value,x,top,width,size=27,color='#182230'):
    p=Paragraph(value,ParagraphStyle('p',fontName='R',fontSize=size,leading=size*1.45,wordWrap='CJK',textColor=HexColor(color)))
    _,height=p.wrap(width,2000);assert top+height<H-65,(top,height);p.drawOn(c,x,H-top-height);return height
def box(x,top,w,height,bg='#FFFFFF'):
    c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor('#CBD5E1'));c.roundRect(x,H-top-height,w,height,8,fill=1,stroke=1)
def start(title,sub):
    global page
    page+=1;c.setPageSize((W,H));c.setFillColor(HexColor('#F8FAFC'));c.rect(0,0,W,H,fill=1,stroke=0)
    c.bookmarkPage('p'+str(page));c.addOutlineEntry(title,'p'+str(page),level=0)
    text('WORKDORI / N01 ONLY',48,32,20,True,'#155EEF');text(title,48,76,42,True);text(sub,48,140,24,color='#475467')
def end():
    text('합성 UI 시제품 · N01만 수정 · 실제 제품·DB·설정·EXE 변경 없음',48,H-52,19,color='#475467');text(f'{page} / 5',1770,H-52,20,True);c.showPage()
def full(mode,title):
    global page
    page+=1;c.setPageSize((1920,1080));c.bookmarkPage('p'+str(page));c.addOutlineEntry(title,'p'+str(page),level=0)
    c.drawImage(str(OUT/('N01-'+mode+'.png')),0,0,width=1920,height=1080,mask='auto');c.showPage()

start('시간의 의미를 구분하고, 증빙에 실제 출고일을 표시합니다','v1.3 전체 검토본의 N01만 수정 · 1920×1080 / Windows 100% / 96 DPI · 2026.11.19')
for x,mode,title in ((48,'before','변경 전'),(976,'after','변경 후')):
    text(title,x,196,28,True,'#155EEF' if mode=='after' else '#475467')
    c.drawImage(str(OUT/('N01-'+mode+'.png')),x,H-246-504,width=896,height=504,mask='auto')
text('① 오늘 출고',48,800,30,True);para('‘시간’은 하나의 상차·하차 필드가 아니었습니다. 승인받은 ‘예정 시각 + 행별 구분’으로 변경했습니다. 기존 시각은 보존하고, 근거 없는 구분은 ‘구분 미확인’, 시간 미정은 ‘미정’으로 표시합니다.',48,856,896,28)
text('② 증빙 확인',976,800,30,True);para('거래처명 / 출고일 / 확인 내용으로 정렬했습니다. 기존 두 건은 실제 출고일 근거가 연결되지 않아 모두 ‘미확인’입니다. 예정일이나 확인 시각으로 대신하지 않습니다.',976,856,896,28)
text('다음 두 페이지는 각각 변경 전·후의 원본 크기 Windows Qt 캡처입니다.',48,1110,25,color='#475467');end()
full('before','N01 변경 전 - 1920×1080 Windows 100%')
full('after','N01 변경 후 - 1920×1080 Windows 100%')

start('시간 필드의 확인 결과와 날짜 표시 기준','원본 합성 자료는 수정하지 않았습니다. 실제 출고·예정 일정·배송 확인 시각은 서로 다른 정보입니다.')
box(48,218,896,880);box(976,218,896,880)
text('시간은 혼합된 공통 필드였습니다',72,242,30,True,'#155EEF')
y=310
for a,b in [
    ('09:00 / 11:30 / 14:00','기존 DISPATCH의 ‘상차일시’와 거래처·날짜·시각이 대조되는 A·E·B 행입니다. ‘상차 예정’으로 표시합니다.'),
    ('10:00~11:00','기존 출고 유형이 방문출고인 D 행입니다. 범위를 그대로 두고 ‘방문 예정’으로 표시합니다.'),
    ('16:00 / 17:00','시각만 있고 구분 근거가 부족한 F 및 합성 완료 표시 행입니다. ‘구분 미확인’입니다.'),
    ('시간 미정','표시를 ‘미정’으로 통일합니다. 기존 문자열은 표시 전용 역할과 툴팁에 보존합니다.')]:
    text(a,72,y,28,True);y+=48;y+=para(b,72,y,848,27)+24
text('이 자료에서 ‘하차 예정’으로 확인되는 행은 없습니다.',72,1030,24,color='#475467')
text('실제 출고일만 출고일 열에 표시',1000,242,30,True,'#155EEF')
y=310
for a,b in [
    ('현재 두 건 모두 미확인','기존 홈 증빙 목록에는 거래처·확인 내용만 있습니다. 실제 출고일 및 출고 식별자에 대한 연결 근거가 없습니다.'),
    ('예정일로 대체하지 않음','별도 PROOFS의 일정과 SHIPMENTS의 day는 실제 출고일로 검증된 값이 아닙니다. 거래처 B는 여러 출고에 있어 이름만으로 결합하지 않습니다.'),
    ('완료 시각으로 대체하지 않음','배송 완료 확인 시각이나 체크리스트 완료 시각은 실제 출고일과 다릅니다. 상태가 완료라는 이유로 날짜를 만들지 않습니다.'),
    ('기존 날짜 표시 형식','확인된 날짜가 있으면 yyyy.MM.dd를 사용합니다. 예: 명시된 2026-11-12 → 2026.11.12. 이 예는 포매터 검사값이며 현재 출고의 실제 날짜가 아닙니다.')]:
    text(a,1000,y,28,True);y+=48;y+=para(b,1000,y,848,27)+24
end()

start('검사 결과 · 보존 범위 · 남은 확인','Windows 네이티브 Qt 100%에서 캡처와 자동 조작을 확인했습니다. 실제 업무 기능이나 EXE 검증은 아닙니다.')
box(48,218,896,880);box(976,218,896,880)
text('검사 결과',72,242,32,True,'#155EEF');text('확인 근거와 제한',1000,242,32,True,'#155EEF')
y=314
for item in [
    f"Windows Qt 검사 {n['passed']}개 통과 / 실패 {n['failed']}개. 실제 화면 1920×1080, 배율 1.0, 창 DPI96, 캡처 1920×1080을 확인했습니다.",
    '기존 시각·방문 범위·다른 열의 값·업무 상태 색상·긴급 ★·선택 600·행 위치를 보존했습니다.',
    '증빙 열 순서와 두 건의 미확인 표시, 날짜 형식·잘못된 날짜 처리, 확인된 날짜를 담을 열 너비를 검사했습니다.',
    '출고일 셀을 눌렀을 때 기존과 같은 증빙 탭으로 이동하는지 확인했습니다. 업무를 완료하지 않습니다.',
    f"범위 보존 검사 {s['passed']}개 통과. N02-N29의 본문·대화상자 전체 픽셀과 제품 파일·이전 시제품 {s['previous_files']}개 파일 해시를 대조했습니다.",
    '초기 툴팁 검사 실패는 공통 표 스타일이 안내를 덮는 문제여서 N01의 설명만 복원했습니다. 대화상자 비교 2건은 활성·초점 차이로 확인돼 같은 조건으로 다시 비교했습니다.'
]:y+=para('• '+item,72,y,848,26)+20
y=314
for item in [
    '시제품 경로: workdori-menu-v02/model.py의 SHIPMENTS → prototype.py의 home → workdori-menu-v03/app.py의 home입니다.',
    '상차 구분의 근거: workdori-menu-v03/fixtures.py의 DISPATCH와 app.py의 상차일시 열입니다. 방문은 기존 출고 유형을 사용합니다.',
    '실제 제품의 loading_date/time, unloading_date/time, visit_date/start는 별도 일정 필드입니다. delivery_state.completed_at은 배송 완료 확인 기록이므로 대신 쓰지 않았습니다.',
    '업무 DB·실제 원문·개인 설정은 열지 않았습니다. 제품 코드·저장 형식·정식 EXE와 기존 54쪽 검토본은 변경하지 않았습니다.',
    '실제 출고일 데이터 연계·다른 PC·125%/150%·실사용자 IME와 장시간 사용성 검사는 미검증입니다. 새 저장 구조나 실제 출고일 입력 기능을 추가하지 않았습니다.'
]:y+=para('• '+item,1000,y,848,26)+20
end();assert page==5;c.save();print(str(PDF))
