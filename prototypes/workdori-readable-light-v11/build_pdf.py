"""Make the eight-screen review PDF from actual Qt screenshots, not drawn mock data."""
from pathlib import Path
import json,hashlib,sys
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from PIL import Image,ImageDraw,ImageFont
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"workdori-readable-light-v1"))
from grid_tokens import COLORS as C

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v11-20261119'
DEST=ROOT/'output/pdf/workdori-readable-light-v11-20261119';DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_대표8화면_선택강조_8px그리드_v1.1_2026-11-19.pdf'
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files'], 'Product source changed'
previous=OUT/'previous-prototypes.json'
previous_ok=None
if previous.exists():
    hashes=json.loads(previous.read_text(encoding='utf-8'))
    previous_ok=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in hashes.items())
    assert previous_ok,'An earlier prototype changed'
test=json.loads((OUT/'after/result.json').read_text(encoding='utf-8'));assert not test['failed']
pdfmetrics.registerFont(TTFont('K','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KB','C:/Windows/Fonts/malgunbd.ttf'))

def lum(h):
    rgb=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return sum(w*(x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for w,x in zip((.2126,.7152,.0722),rgb))
def contrast(a,b):
    x,y=sorted((lum(a),lum(b)));return round((y+.05)/(x+.05),2)
PAIRS=[('기본 글자',C['text'],C['surface']),('보조 글자',C['helper'],C['auxiliary']),
    ('주요 버튼','#FFFFFF',C['blue']),('선택',C['blue'],C['selected']),
    ('완료',C['success'],C['success_bg']),('진행',C['info'],C['info_bg']),
    ('확인 필요',C['warning'],C['warning_bg']),('오류',C['danger'],C['danger_bg']),
    ('대기',C['waiting'],C['waiting_bg']),('취소',C['cancelled'],C['cancelled_bg']),
    ('비활성',C['helper'],C['cancelled_bg']),('입력 경계',C['control'],C['surface'])]
ratios={n:contrast(f,b) for n,f,b in PAIRS}
assert all(ratios[n]>=4.5 for n,_,_ in PAIRS if n!='입력 경계')
assert ratios['입력 경계']>=3

from review_notes import NOTES
W,H=1920,1260
c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 대표 8화면 - 고가시성 라이트 디자인 검토 v1.0')
c.setAuthor('업무돌이 UI 디자인 검토')
page=0
def rect(x,y,w,h,bg,line=None,r=10):
    c.setFillColor(HexColor(bg));c.setStrokeColor(HexColor(line or bg));c.roundRect(x,y,w,h,r,stroke=bool(line),fill=1)
def text(t,x,y,size=24,bold=False,color=None):
    c.setFillColor(HexColor(color or C['text']));c.setFont('KB' if bold else 'K',size);c.drawString(x,y,t)
def para(t,x,y,width,size=26,color=None,bold=False):
    sty=ParagraphStyle('p',fontName='KB' if bold else 'K',fontSize=size,leading=size*1.5,textColor=HexColor(color or C['text']),wordWrap='CJK')
    p=Paragraph(t,sty);_,h=p.wrap(width,2000);p.drawOn(c,x,y-h);return h
def start(kicker,title,sub=''):
    global page
    page+=1;c.setFillColor(HexColor(C['canvas']));c.rect(0,0,W,H,fill=1,stroke=0)
    text(kicker,48,H-48,20,True,C['blue']);text(title,48,H-110,42,True)
    if sub:text(sub,48,H-150,23,color=C['helper'])
def footer():
    text('디자인 검토용 · 합성 자료 · 실제 제품·DB·설정·EXE 변경 없음',48,35,19,color=C['helper'])
    text(f'{page:02d} / 20',1750,35,20,bold=True,color=C['helper']);c.showPage()
def image(path,x,y,w,h):c.drawImage(str(path),x,y,width=w,height=h,preserveAspectRatio=True,anchor='c',mask='auto')

# 01: opening overview. Small previews are only a map; each screen also has a full page.
start('WORKDORI / READABILITY FIRST','선택은 또렷하게, 간격은 일정하게','대표 8화면 · 고가시성 라이트 v1.1 · 2026.11.19 · 기준 1920 × 1080')
rect(48,937,1824,112,C['selected'])
text('선택 행 600 · 8px 기반 공통 정렬',76,1000,34,True)
text('기존 색상 유지 · 본문 18px / 보조 16px 유지 · 대표 8화면만 적용',76,958,25)
for i,(code,(name,_)) in enumerate(NOTES.items()):
    x=48+(i%4)*461;y=586-(i//4)*322
    rect(x,y,441,297,'#FFFFFF',C['line'])
    image(OUT/'after'/f'{code}.png',x+10,y+43,421,237)
    text(code+'  '+name,x+16,y+16,23,True)
para('이 문서는 화면 디자인 검토 자료입니다. 업무 기능·저장 형식·실제 원문은 변경하지 않았습니다. 기존 라이트 v1.0 시제품은 비교용으로 보존했습니다.',60,215,1790,26)
text('다음 페이지: 디자인 기준 → 조작 예시 → 화면별 전후 비교와 전체 화면 → 검토 결과',60,86,24,color=C['helper']);footer()

# 02: tokens and measured contrast.
start('DESIGN RULES','8px 그리드와 기존 색상 기준','색상의 역할을 통일하고, 비활성 상태에서도 이름을 읽을 수 있게 합니다.')
for i,(role,size,note) in enumerate([('작은 간격','4px','세부 요소 연결'),('기본 간격','8px','항목명·입력칸'),('일반 간격','16px','같은 업무의 조작'),('큰 영역 간격','24px','목록·상세 사이')]):
    x=48+i*461;rect(x,851,441,191,'#FFFFFF',C['line']);text(role,x+24,995,25,True);text(size,x+24,927,48,True,C['blue']);text(note,x+24,881,23,color=C['helper'])
for i,(name,fg,bg) in enumerate(PAIRS[:11]):
    x=48+(i%4)*461;y=629-(i//4)*158
    rect(x,y,441,139,bg,C['line']);text(name,x+20,y+95,25,True,fg);text(fg+' / '+bg,x+20,y+59,21,color=fg);text(str(ratios[name])+':1',x+20,y+22,24,True,fg)
text('외곽 32px · 본문 18px · 보조 16px · 버튼 48px · 표 헤더 64px',48,239,25,True)
para('팔레트는 v1.0 그대로입니다. 일반 행은 400, 선택 행은 Semibold 600으로 표시합니다. 선택은 블루 경계로, 업무 상태는 기존 배경·문구로 구분하며 AJ 주황 40%도 유지합니다.',48,190,1800,25)
text('수치 검사는 지정 색상 기준입니다. 실제 모니터·시력·사용 편의성까지 검증한 결과는 아닙니다.',48,76,22,color=C['helper']);footer()

# 03: actual Qt component rendering and table examples.
start('COMPONENTS','일반 행 400 / 선택 행 600','복수 선택 예시에서도 선택된 모든 행에 같은 강조 규칙을 적용합니다. 아래 표는 합성 검증용입니다.')
image(OUT/'after/multi-selection-example.png',48,610,1824,456)
text('선택과 업무 상태를 겹쳐도 두 의미가 남습니다.',48,550,30,True)
for i,(code,box,caption) in enumerate([
    ('N01',(281,563,1235,643),'증빙 확인 노랑 + 선택 블루 선'),
    ('N08',(281,409,1275,490),'AJ 수량 수정 주황 40% + 선택 블루 선'),
    ('N16',(281,372,1114,453),'일반 행: 선택 블루 / 호버는 보조 회색')]):
    im=Image.open(OUT/'after'/f'{code}.png');im.crop(box).save(OUT/f'{code}-state-crop.png')
    x=48+i*615;rect(x,255,594,233,'#FFFFFF',C['line'])
    image(OUT/f'{code}-state-crop.png',x+14,315,566,145);para(caption,x+18,298,555,21)
para('일반·선택 모두 같은 줄바꿈·생략·텍스트 시작 위치를 사용합니다. 굵기 변경으로 행 높이·열 너비가 달라지지 않습니다. 원래 단일 선택 화면에 복수 선택 기능을 추가한 것은 아닙니다.',48,208,1800,25)
text('체크·선택·취소·저장 등 기존 동작의 의미는 바꾸지 않았습니다.',48,86,24,color=C['helper']);footer()

# 04-19: exactly eight pairs and eight full captures.
for code,(name,notes) in NOTES.items():
    start(code+' / BEFORE & AFTER',name+' · 변경 전후 비교','같은 합성 자료와 같은 화면 구조를 기준으로 비교합니다. 전체 원본 크기는 다음 페이지에서 확인하세요.')
    for i,side in enumerate(('before','after')):
        x=48+i*932;text('변경 전 · 라이트 v1.0' if side=='before' else '변경 후 · 공통 규칙 v1.1',x,1035,27,True)
        rect(x,505,892,504,'#FFFFFF',C['line'],0);image(OUT/side/f'{code}.png',x+2,507,888,500)
    for i,(head,body) in enumerate(notes):
        x=48+i*615;rect(x,148,594,294,'#FFFFFF',C['line']);para(head,x+24,405,546,28,bold=True);para(body,x+24,345,546,25)
    text('보존: 기존 정보·업무 상태·사용자 확인 절차 · 실제 저장 기능 미연결',48,89,23,color=C['helper']);footer()
    start(code+' / FULL SCREEN',name+' · 1920 × 1080 전체 화면')
    image(OUT/'after'/f'{code}.png',36,96,1848,1039.5)
    footer()

# 20: measured scope vs unverified environments.
start('REVIEW RESULTS','확인한 것과 남은 검증','이 자료는 대표 화면의 디자인 검토이며 실제 업무 프로그램의 적용·배포 보고서가 아닙니다.')
rect(48,769,1824,277,'#FFFFFF',C['line'])
text('합성 시제품 검사 '+str(test['passed'])+'개 통과 / 실패 0개',76,987,34,True,C['success'])
para('8개 화면 렌더링, 선택 600·일반 400, 행 높이·열 너비·줄바꿈·텍스트 위치 보존을 확인했습니다. 간격은 8·16·24px, 표 헤더는 64px로 검사했습니다.',76,941,1768,27)
para('기존 70개 검사에 선택·그리드 검사를 더했습니다. 복수 선택 공통 렌더링, 색상 유지, 미저장 보호, 1·5·20행, 날짜 독립, AJ 확인, 달력 2:1도 합성 자료로 확인했습니다.',76,854,1768,27)
rect(48,452,892,275,C['selected']);text('실제 제품은 변경하지 않음',76,669,30,True,C['blue'])
para('제품 소스·모듈·빌드 스크립트 해시가 작업 전과 같습니다. 기존 시제품 파일은 그대로 두고 별도 폴더에 작성했습니다. DB와 네트워크 연결은 캡처 과정에서 차단했습니다.',76,620,836,26)
rect(980,452,892,275,C['warning_bg']);text('환경·사용자 검증은 아직 남음',1008,669,30,True,C['warning'])
para('Windows 실제 모니터 100%·125%·150%, 다른 PC, 어르신 실사용·시력 조건, 실제 키보드·IME 검증은 수행하지 않았습니다. Qt offscreen 배율 1의 렌더링입니다.',1008,620,836,26)
para('남은 검토: 굵은 글자 폭을 미리 확보하므로 일부 긴 이름이 v1.0보다 일찍 생략될 수 있습니다. 원본은 보존하고 툴팁·상세에서 전체 값을 확인합니다. 작은 창 배치, 실제 배율, 툴팁 발견성은 추가 확인이 필요합니다. 이번에는 대표 8개만 적용했습니다.',48,391,1800,28)
text('승인 후 다음 단계: 대표 화면 조정 → 나머지 화면 검토 → 제품 적용 여부 별도 결정',48,156,29,True)
text('새 EXE 빌드·실제 업무 DB·원문·개인 설정·저장 형식 변경: 수행하지 않음',48,91,25,color=C['helper']);footer()
assert page==20
c.save()

# Eight unchanged full-resolution captures can also be reviewed individually.
overview=Image.new('RGB',(1920,750),'#F8FAFC');draw=ImageDraw.Draw(overview)
font=ImageFont.truetype('C:/Windows/Fonts/malgunbd.ttf',23)
for i,(code,(name,_)) in enumerate(NOTES.items()):
    x=16+i%4*480;y=16+i//4*370
    im=Image.open(OUT/'after'/f'{code}.png').resize((464,261));overview.paste(im,(x,y));draw.text((x,y+275),code+' '+name,font=font,fill=C['text'])
overview.save(OUT/'overview.png')
summary={'screens':list(NOTES),'pdf_pages':20,'qt_checks_passed':test['passed'],'qt_checks_failed':0,
    'source_manifest_unchanged':True,'previous_prototype_hashes_unchanged':previous_ok,
    'contrast_ratios':ratios,'physical_dpi_verified':False,'user_usability_verified':False,'actual_product_modified':False,
    'pdf':str(PDF),'prototype':'prototypes/workdori-readable-light-v11/app.py'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
