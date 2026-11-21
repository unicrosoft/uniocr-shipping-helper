"""Whole UI review catalog, from actual synthetic Qt widget captures."""
from pathlib import Path
import json,hashlib,sys
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from catalog import CATALOG,EXTRA_NAMES

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v13-all-20261119'
DEST=ROOT/'output/pdf/workdori-readable-light-v13-all-20261119';DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_UI_v1.3_전체화면_검토본_2026-11-19.pdf'
result=json.loads((OUT/'result.json').read_text(encoding='utf-8'))
window=json.loads((OUT/'window-result.json').read_text(encoding='utf-8'))
assert result['failed']==window['failed']==0
sys.path.insert(0,str(ROOT/'scripts'));from module_manifest import manifest
assert manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files']
previous=json.loads((OUT/'previous-prototypes.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in previous.items())
fonts=ROOT/'prototypes/workdori-readable-light-v12/assets/fonts'
for name,file in (('R','Pretendard-Regular.ttf'),('B','Pretendard-Bold.ttf')):pdfmetrics.registerFont(TTFont(name,str(fonts/file)))
C=dict(bg='#F8FAFC',surface='#FFFFFF',aux='#F1F5F9',text='#182230',muted='#475467',line='#CBD5E1',blue='#155EEF',selected='#E8F0FF')
W,H=1920,1260
TOTAL=4+len(result['shots'])+len(result['extra'])
c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 UI v1.3 - 전체 화면 검토본 N01-N29');c.setAuthor('업무돌이 UI 시제품 검토')
page=0;pages=[]
def box(x,top,w,height,bg='#FFFFFF',line='#CBD5E1'):
    c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor(line));c.roundRect(x,H-top-height,w,height,8,fill=1,stroke=1)
def text(s,x,top,size=26,bold=False,color=None):
    c.setFillColor(HexColor(color or C['text']));c.setFont('B' if bold else 'R',size);c.drawString(x,H-top-size,s)
def para(s,x,top,width,size=27,bold=False,color=None):
    p=Paragraph(s,ParagraphStyle('p',fontName='B' if bold else 'R',fontSize=size,leading=size*1.45,wordWrap='CJK',textColor=HexColor(color or C['text'])))
    _,height=p.wrap(width,2000);assert top+height<H-48,(s,top,height);p.drawOn(c,x,H-top-height);return height
def img(file,x,top,w,height):c.drawImage(str(file),x,H-top-height,width=w,height=height,mask='auto',preserveAspectRatio=True,anchor='c')
def start(kicker,title,subtitle):
    global page
    page+=1;c.setPageSize((W,H));c.setFillColor(HexColor(C['bg']));c.rect(0,0,W,H,fill=1,stroke=0)
    c.bookmarkPage('p'+str(page));c.addOutlineEntry(title,'p'+str(page),level=0)
    text(kicker,48,32,20,True,C['blue']);text(title,48,76,42,True);text(subtitle,48,140,24,color=C['muted'])
def end():
    text('디자인 검토용 · 합성 자료 · 실제 제품·DB·설정·EXE 변경 없음',48,H-52,19,color=C['muted'])
    text(f'{page:02d} / {TOTAL}',1740,H-52,19,True,C['muted']);c.showPage()
    pages.append(dict(page=page,size=[W,H],type='notes'))
def screen(shot,extra=False):
    global page
    page+=1;code=shot['code'];title,status,note=CATALOG[code]
    key=Path(shot['file']).stem
    if extra:title=EXTRA_NAMES[key]
    c.setPageSize((1920,1200));c.setFillColor(HexColor(C['bg']));c.rect(0,0,1920,1200,fill=1,stroke=0)
    c.bookmarkPage('p'+str(page));c.addOutlineEntry(code+' '+title,'p'+str(page),level=0)
    c.setFillColor(HexColor(C['text']));c.setFont('B',26);c.drawString(32,1158,('추가 상태 · ' if extra else '')+code+'  '+title)
    c.setFillColor(HexColor(C['blue']));c.setFont('B',20);c.drawRightString(1760,1162,status)
    c.setFillColor(HexColor(C['muted']));c.setFont('R',20);c.drawRightString(1888,1162,f'{page:02d} / {TOTAL}')
    c.drawImage(str(OUT/'screens'/shot['file']),0,60,width=1920,height=1080,mask='auto')
    prefix='Qt 위젯 합성 캡처 · ' if shot['modal_composite'] else ''
    p=Paragraph(prefix+note,ParagraphStyle('foot',fontName='R',fontSize=20,leading=24,wordWrap='CJK',textColor=HexColor(C['muted'])))
    _,height=p.wrap(1856,54);assert height<=48,(key,height);p.drawOn(c,32,54-height)
    c.showPage();pages.append(dict(page=page,size=[1920,1200],type='screen',code=code,file=shot['file']))

start('WORKDORI / HIGH VISIBILITY LIGHT','v1.3 기준을 전체 UI 시제품으로 확대했습니다',
      f"N01-N29 · 기본 29화면 + 조작 상태 {len(result['extra'])}개 · 1920×1080 / Qt 100% · 2026.11.19")
for i,code in enumerate(('N02','N13','N22','N25')):
    x=48+(i%2)*928;top=202+(i//2)*486;box(x,top,896,478)
    text(code+'  '+CATALOG[code][0],x+24,top+16,27,True)
    img(OUT/'screens'/(code+'.png'),x+80,top+56,736,414)
text('기존 팔레트·Pretendard·Lucide·8px 그리드·선택 행 600 유지 / OCR 구조·미확정 설계 보호',48,1174,24,color=C['muted']);end()

start('SCREEN INDEX','전체 화면 찾아보기','N01-N29를 화면 번호순으로 정리했습니다. PDF 책갈피에서 추가 조작 상태로 바로 이동할 수 있습니다.')
for i,(code,(title,status,note)) in enumerate(CATALOG.items()):
    col=0 if i<15 else 1;r=i if col==0 else i-15;x=48+col*928;y=210+r*64
    if r%2==0:box(x,y,896,60,C['aux'],C['aux'])
    text(code,x+16,y+10,25,True,C['blue']);text(title,x+116,y+7,25,True)
    text(status,x+116,y+37,17,color=C['muted']);text(f'{i+4:02d}쪽',x+800,y+12,24,color=C['muted'])
text(f"{33}~{TOTAL-1}쪽: 상세 탭·긴 입력·오류/확인·20건 일정·기존 업무일지·복원 시연 / 마지막: 검증 결과",48,1174,23,color=C['muted']);end()

start('COMMON RULES / PROTECTED SCOPE','보기는 통일하고, 기존 조작과 미확정 경계는 유지','이 문서는 실제 제품 구현·업무 기능 검증 또는 정식 UI 최종 승인을 의미하지 않습니다.')
box(48,218,896,880);box(976,218,896,880)
text('공통 표시 기준',72,242,32,True,C['blue']);text('이번에도 유지한 것',1000,242,32,True,C['blue'])
y=314
for title,body in [
    ('글꼴과 크기','Pretendard 1.3.9. 본문·표·입력 18px, 보조 16px, 화면 제목 28px. 숫자는 tnum을 사용합니다.'),
    ('간격과 조작 영역','8px 그리드와 4px 보조 간격, 기본 버튼 48px. N12는 승인된 가로 간격 12px을 유지합니다.'),
    ('선택과 상태','일반 400 / 선택 600. 공통 텍스트 배치로 선택 시 줄바꿈과 위치가 흔들리지 않게 합니다. 업무 상태 배경은 유지합니다.'),
    ('긴 내용','표·목록의 툴팁과 별도 스크롤 본문으로 전체 내용을 확인합니다. 입력폼 저장·취소 위치는 하단으로 통일합니다.'),
    ('주력 공간 확보','기존 요일별 7행은 그대로입니다. 범위·선택 메뉴를 탭 옆으로 옮기고 64px 행·48px 헤더로 7일을 함께 표시합니다.')]:
    text(title,72,y,28,True);y+=48;y+=para(body,72,y,848,26)+26
y=314
for title,body in [
    ('N22 / N23 OCR','원본·검수의 5:4 좌우 구조, 필드·값·버튼 순서와 기존 간격을 동일한 빌더로 유지합니다. 공통 색상과 글꼴만 적용합니다.'),
    ('N24 / N25 설계 미확정','독립 목록·통합 여부 및 역할은 확정하지 않습니다. 명시적인 상세 이동만 시연하며 자동 승인·완료·OCR 재실행을 추가하지 않습니다.'),
    ('입력과 확인','미저장 입력 보호, 저장 실패 안내, AJ 저장 전 확인, 날짜 독립, 수기 요청문 구분을 유지합니다. 모두 기존 합성 시연 범위입니다.'),
    ('기존 시안 보존','대표 화면과 앞선 시제품 폴더를 변경하지 않습니다. N30-N34는 구 라이트 비교 복제본이며 별도 기능 화면으로 늘리지 않습니다.'),
    ('검증 환경','Qt offscreen 배율 1.0의 1920×1080 렌더링입니다. 실제 Windows 모니터·IME, 125%/150% 및 다른 PC 검증은 하지 않았습니다.')]:
    text(title,1000,y,28,True);y+=48;y+=para(body,1000,y,848,26)+26
text('기존 자산 재사용: Lucide 1.75.0 SVG / Pretendard 1.3.9 · 공식 라이선스와 버전 기록도 이전 폴더 그대로 보존',48,1136,24,color=C['muted']);end()

for shot in result['shots']:screen(shot)
for shot in result['extra']:screen(shot,True)

start('VERIFICATION / LIMITS','UI 검사 결과와 실제 제품 검증은 구분합니다','실제 업무 DB·원문·개인 설정을 열지 않았고 제품 코드·정식 EXE를 변경하거나 빌드하지 않았습니다.')
box(48,218,896,880);box(976,218,896,880)
text('이번에 확인한 것',72,242,32,True,C['blue']);text('발견·보완·미검증',1000,242,32,True,C['blue'])
y=314
for body in [
    f"전체 UI 검사 {result['passed']}개 통과 / 실패 {result['failed']}개. N01-N29의 1920×1080 크기, 고정 조작 접근, Pretendard 표시를 확인했습니다.",
    f"미리보기 창 검사 {window['passed']}개 통과 / 실패 {window['failed']}개. 메뉴 이동, 미저장 코멘트·편집 보호, 명시적 저장 후 닫기를 확인했습니다.",
    'N02·N10·N11·N12는 같은 합성 자료와 선택 조건에서 기존 v1.3의 주요 본문 픽셀이 같았습니다.',
    'N22·N23은 기존 필드·값·버튼 순서·레이아웃과 좌우 비율 대조를 통과했습니다. 실제 OCR 인식 검사는 아닙니다.',
    '주력 7일 표시·20건 선택, 일력 선택/완료 분리, 코멘트 보호, AJ 확인 취소/저장, 미확정 역할 표시를 확인했습니다.',
    f"제품 파일과 이전 시제품 {result['previous_files']}개 파일을 SHA-256으로 대조해 변경 없음을 확인했습니다."
]:y+=para('• '+body,72,y,848,26)+22
y=314
for body in [
    '초기 확대 검사에서 품목 수 변경 전후 열 너비 1건이 실패했습니다. 신규 선택 경로에 빠진 기존 열 너비 적용 단계를 연결한 뒤 최종 재검사에서 통과했습니다.',
    '주력의 겹침은 범위 메뉴 위치로, 배차·증빙 상세의 헤더만 남던 표는 본문 스크롤로 보완했습니다. 기존 품목표의 합성 문구가 문자별 셀로 표시되던 오류는 같은 5개 값을 1행 5열로 교정했습니다.',
    'N04 상세는 계속 재검토 대상입니다. N24/N25의 역할·통합 여부와 자동 업무 기록 정책을 확정하지 않았습니다.',
    '모든 입력·체크·삭제는 합성 메모리에만 적용합니다. 종료 후 실제 저장·재실행, OCR·외부 배차·프린터·백업 복원은 미구현 시연 또는 미검증입니다.',
    '실제 Windows 화면 100% 직접 조작, 125%/150%, 다른 PC, 정식 EXE는 검증하지 않았습니다. 가독성 수치와 자동 검사를 사람의 사용성 검증으로 간주하지 않습니다.'
]:y+=para('• '+body,1000,y,848,26)+22
text('대화상자 전체 맥락 이미지는 Qt 바탕 위젯과 대화상자 캡처를 해당 위치에 합성했습니다. 각각의 원본 캡처도 보존합니다.',48,1136,23,color=C['muted']);end()
assert page==TOTAL,(page,TOTAL)
c.save()
(DEST/'pages.json').write_text(json.dumps(dict(pdf=PDF.name,page_count=TOTAL,pages=pages),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(pdf=str(PDF),pages=TOTAL,screens=len(result['shots']),variants=len(result['extra'])),ensure_ascii=False))
