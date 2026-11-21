"""Review-only PDF: actual Qt captures, no invented product or print output."""
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v13-20261119'
DEST=ROOT/'output/pdf/workdori-readable-light-v13-20261119'
DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_4화면_정렬_마감_달력_v1.3_2026-11-19.pdf'
ui=json.loads((OUT/'after/result.json').read_text(encoding='utf-8'))
comparison=json.loads((OUT/'comparison-result.json').read_text(encoding='utf-8'))
assert ui['failed']==comparison['failed']==0
fonts=ROOT/'prototypes/workdori-readable-light-v12/assets/fonts'
for name,file in (('R','Pretendard-Regular.ttf'),('B','Pretendard-Bold.ttf')):
    pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
C=dict(bg='#F8FAFC',surface='#FFFFFF',aux='#F1F5F9',ink='#182230',muted='#475467',line='#CBD5E1',blue='#155EEF',selected='#E8F0FF')
W,H=1920,1260
c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 UI v1.3 - N02 / N10 / N11 / N12 검토')
c.setAuthor('업무돌이 UI 디자인 검토')
page=0

def box(x,top,w,h,bg='#FFFFFF',line='#CBD5E1'):
    c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor(line));c.roundRect(x,H-top-h,w,h,8,fill=1,stroke=1)
def text(s,x,top,size=26,bold=False,color=None):
    c.setFillColor(HexColor(color or C['ink']));c.setFont('B' if bold else 'R',size);c.drawString(x,H-top-size,s)
def para(s,x,top,width,size=27,bold=False,color=None):
    p=Paragraph(s,ParagraphStyle('p',fontName='B' if bold else 'R',fontSize=size,leading=size*1.5,
        wordWrap='CJK',textColor=HexColor(color or C['ink'])))
    _,height=p.wrap(width,2000);p.drawOn(c,x,H-top-height)
    assert top+height<=H-64,(s,top,height)
    return height
def img(path,x,top,w,h):
    c.drawImage(str(path),x,H-top-h,width=w,height=h,mask='auto',preserveAspectRatio=True,anchor='c')
def start(kicker,title,subtitle=''):
    global page
    page+=1;c.setPageSize((W,H));c.setFillColor(HexColor(C['bg']));c.rect(0,0,W,H,fill=1,stroke=0)
    c.bookmarkPage('page'+str(page));c.addOutlineEntry(title,'page'+str(page),level=0)
    text(kicker,48,32,20,True,C['blue']);text(title,48,76,42,True)
    if subtitle:text(subtitle,48,140,24,color=C['muted'])
def end():
    text('UI 시제품 · 합성 자료 · 실제 제품·DB·설정·EXE 변경 없음',48,H-52,19,color=C['muted'])
    text(f'{page:02d} / 14',1740,H-52,19,True,C['muted']);c.showPage()
def full(code,filename,title):
    global page
    page+=1;c.setPageSize((1920,1080));c.bookmarkPage('page'+str(page));c.addOutlineEntry(title,'page'+str(page),level=0)
    c.drawImage(str(OUT/'after'/filename),0,0,width=1920,height=1080,mask='auto');c.showPage()

NOTES={
 'N02':('출고 조회',
    ['월 표기와 일 날짜의 위치·형식이 달라 연월을 비교하기 어려웠습니다.',
     '월별·일별 조작부의 높이와 버튼 폭이 달랐습니다.'],
    ['연월을 yyyy.MM으로 맞추고 실제 글자의 시작점·기준선도 일치시켰습니다.',
     '날짜칸 208×48px / 이전·다음 128×48px / 이번 달·오늘 112×48px로 정렬했습니다.',
     '두 영역의 제목·조작부·결과 표 시작선을 맞췄습니다. 날짜는 독립, 검색 조건은 기존 공통 적용입니다.']),
 'N10':('KPP 관리',
    ['전체 합계와 장소별 카드가 표 위에 가로로 놓여 있었습니다.',
     '상세 탭과 목록을 읽으려면 요약 아래로 시선을 옮겨야 했습니다.'],
    ['왼쪽 360px에 기존 합계·장소별 잔량, 오른쪽에 기존 상세 목록을 배치했습니다.',
     '두 영역 제목의 상단을 맞추고 사이 간격은 24px로 통일했습니다.',
     '전체 30장 / 사천 12장 / 청주 18장 및 잔량·출고·회수·조정 탭과 원래 행을 유지했습니다.']),
 'N11':('마감·정산',
    ['운송비와 AJ 파레트의 2영역 구성이었습니다.',
     '운송업체 라디오와 출력 범위 확인 진입점이 없었습니다.'],
    ['운송비 영역에 전체(기본)·제이엘·고쏙 라디오를 추가했습니다. AJ에는 적용하지 않습니다.',
     '선택한 업체에 따라 표시 행·확정 운임 합계·인쇄 대상 요약이 함께 바뀝니다.',
     '증빙 인쇄 버튼은 현재 조회 대상·기간을 확인하는 창을 엽니다. 실제 인쇄와 회사 양식은 연결하지 않았습니다.']),
 'N12':('달력 및 할 일',
    ['달력 날짜 칸의 실제 가로 간격은 24px, 세로 간격은 8px였습니다.',
     '할 일마다 수정·삭제 버튼이 항상 표시됐습니다.'],
    ['가로 간격만 12px로 줄였습니다. 세로 8px, 날짜 칸 크기, 달력:할 일 2:1은 유지했습니다.',
     '할 일 오른쪽에 48×48px 더보기를 두고, 수정·삭제는 해당 카드 내부 메뉴로 옮겼습니다.',
     '다른 항목을 덮지 않고 아래로 밀어냅니다. 체크박스 위치·완료 체크·수정 취소·삭제 확인은 유지했습니다.'])}

def compare(code):
    title,before,after=NOTES[code]
    start(code+' / BEFORE & AFTER',title+' · 변경 전후','왼쪽 v1.2 / 오른쪽 v1.3 · 같은 합성 자료 · 다음 페이지에 1920×1080 전체 화면')
    for x,mode,label in ((48,'before','변경 전 · v1.2'),(976,'after','변경 후 · v1.3')):
        text(label,x,190,26,True,C['blue'] if mode=='after' else C['muted'])
        img(OUT/mode/(code+'.png'),x,238,896,504)
    for x,title,items in ((48,'기존 화면',before),(976,'이번 수정',after)):
        text(title,x,790,29,True)
        y=846
        for item in items:
            y+=para('• '+item,x,y,896,27)+16
    end()

# 1. Four-screen navigation, no unrelated redesign.
start('WORKDORI / HIGH VISIBILITY LIGHT','요청한 네 화면만, 기준선과 조작을 정리했습니다',
      'UI v1.3 · Pretendard + Lucide · 1920×1080 / Qt 100% · 2026.11.19')
for i,code in enumerate(NOTES):
    x=48+(i%2)*928;top=202+(i//2)*486
    box(x,top,896,478)
    text(code+'  '+NOTES[code][0],x+24,top+16,27,True)
    img(OUT/'after'/(code+'.png'),x+80,top+56,736,414)
text('색상·18px 본문·8px 그리드·선택 행 600 유지 / 실제 인쇄·제품 적용은 진행하지 않았습니다.',48,1174,24,color=C['muted']);end()

# 2-5. Alignment and side-by-side KPP.
for code in ('N02','N10'):
    compare(code);full(code,code+'.png',code+' '+NOTES[code][0]+' - 수정 후 전체 화면')

# 6-8. Carrier selection and full screens.
compare('N11');full('N11','N11.png','N11 마감·정산 - 전체 업체')
full('N11','N11-JL.png','N11 마감·정산 - 제이엘 선택 / AJ 유지')

# 9. Print scope is a review UI, never actual printing.
start('N11 / PRINT SCOPE','증빙 인쇄 · 현재 조회 대상과 범위를 먼저 확인',
      '선택 행만이 아닌 현재 표시 결과 전체가 기준입니다. 인쇄 양식과 출력 항목은 별도 검토합니다.')
img(OUT/'after/N11-print-scope.png',48,218,1100,792)
box(1192,218,680,792)
y=250
for title,body in [
    ('조회와 출력의 일치','제이엘 13건 · 확정 운임 2,080,000원. 운송업체 선택은 운송비에만 적용됩니다.'),
    ('AJ는 별도 대상','AJ 26건 · 문서 기재 수량 195판은 그대로입니다. 실제 이동·지급·마감 완료를 뜻하지 않습니다.'),
    ('이 단계의 한계','대상 체크와 범위 확인까지만 동작합니다. 인쇄 버튼은 비활성이고 프린터를 호출하지 않습니다.'),
    ('미적용 기간 보호','기간을 바꿔도 기존 조회 버튼은 미연결 상태입니다. 새 기간으로 조회된 것처럼 출력하지 않도록 안내합니다.')]:
    text(title,1216,y,28,True);y+=48;y+=para(body,1216,y,632,26)+26
text('운송비/AJ 대상 체크는 검토용 제안입니다. 실제 회사 양식·출력 항목은 아직 확정하지 않았습니다.',48,1114,25,color=C['muted']);end()

# 10-12. Calendar spacing and inline task actions.
compare('N12');full('N12','N12.png','N12 달력 및 할 일 - 수정 후 전체 화면')
full('N12','N12-menu-open.png','N12 할 일 - 더보기 메뉴 펼침 / 체크 상태 유지')

# 13. Confirmation and the memory-only boundary.
start('N12 / TASK ACTIONS','더보기 → 수정·삭제, 기존 확인 절차는 유지',
      '메뉴는 해당 항목 내부에서 펼쳐져 다른 항목을 가리지 않습니다. 완료 체크와 메뉴 열기는 별도 동작입니다.')
img(OUT/'after/N12-delete-confirm.png',48,235,1000,480)
box(1100,218,772,840)
y=250
for title,body in [
    ('기본 목록','체크박스·제목·더보기만 표시합니다. 더보기는 48px 클릭 영역이며 수정·삭제는 평소 숨깁니다.'),
    ('수정','현재 제목으로 편집을 시작합니다. 빈값은 저장할 수 없고, 취소하면 기존 제목과 체크 상태를 유지합니다.'),
    ('삭제','현재 수정된 제목을 다시 보여주고 확인을 받습니다. 취소하면 그대로, 승인하면 선택한 합성 항목만 지웁니다.'),
    ('메뉴 닫기','더보기를 다시 누르거나 Esc를 누르면 닫습니다. 다른 항목 메뉴를 열면 기존 메뉴가 접힙니다.')]:
    text(title,1124,y,28,True);y+=48;y+=para(body,1124,y,724,27)+26
para('이 시제품은 합성 자료를 메모리에서만 다룹니다. 실제 저장·삭제를 하지 않으며, 종료 후 시험 입력은 사라집니다. 실제 제품의 저장 규칙을 변경하거나 대체한 것이 아닙니다.',48,815,1000,29)
text('삭제 확인 화면의 제목은 수정 후의 현재 값으로 표시되는지 검사했습니다.',48,1040,24,color=C['muted']);end()

# 14. Verification and explicit exclusions.
start('VERIFICATION / SCOPE','확인한 결과와 아직 확인하지 않은 범위',
      '자동 검사 통과를 실제 업무 환경·물리 모니터·정식 EXE 검증과 동일하게 보고하지 않습니다.')
box(48,218,896,880);box(976,218,896,880)
text('확인한 것',72,242,32,True,C['blue']);text('검증하지 않은 것 / 남은 검토',1000,242,32,True,C['blue'])
y=310
for body in [
    f"Qt 6.12 offscreen / 배율 1.0 / 1920×1080에서 조작 검사 {ui['passed']}개 통과, 실패 {ui['failed']}개.",
    f"전후·보존 비교 {comparison['passed']}개 통과. N01·N05·N08·N16은 전체 화면 픽셀 동일.",
    'N02 날짜 독립·공통 검색·글자 기준선, N10 기존 4탭, N11 업체별 표시·AJ 유지·대상 확인을 검사했습니다.',
    'N12 메뉴·수정·삭제 취소/승인·체크 상태·긴 제목·달 이동을 검사했습니다. 기존 미저장 입력 보호도 확인했습니다.',
    'KPP·운송비·AJ의 원래 합성 행을 비교했습니다. 달력 날짜 칸 크기·세로 간격·2:1 비율을 유지했습니다.',
    '제품 파일과 이전 시제품 690개 파일은 SHA-256 대조로 변경 없음을 확인했습니다.'
]:y+=para('• '+body,72,y,848,27)+22
y=310
for body in [
    '실제 Windows 디스플레이 배율 100%의 물리 모니터에서 사람이 직접 조작한 검사는 하지 않았습니다.',
    '125%·150% 및 반응형 레이아웃은 이번 요청 범위 밖으로, 실행하지 않았습니다.',
    '실제 프린터·회사 양식·출력 항목·정식 EXE·실제 업무 DB의 저장/복원 검사는 수행하지 않았습니다.',
    '기존 N11의 임의 기간 조회는 미연결입니다. 이번 시안은 현재 표시된 합성 자료의 업체 구분과 출력 범위 확인에 한정합니다.',
    '운송비/AJ 출력 대상 선택 UI와 항목 내부에서 펼치는 더보기 메뉴는 화면을 보고 검토할 수 있도록 제안했습니다.',
    '팔레트·폰트·아이콘·선택 행 규칙은 재사용했습니다. 일반 사용자의 가독성 평가는 별도로 필요합니다.'
]:y+=para('• '+body,1000,y,848,27)+22
text('사용 자산: Pretendard 1.3.9 / Lucide 1.75.0. 추가 SVG 2개의 버전·해시·라이선스 고지를 함께 보존했습니다.',48,1136,24,color=C['muted']);end()
assert page==14,page
c.save()
print(str(PDF))
