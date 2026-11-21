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
from light_tokens import COLORS as C

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v1-20261119'
DEST=ROOT/'output/pdf/workdori-readable-light-v1-20261119';DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_대표8화면_고가시성라이트_전후비교_2026-11-19.pdf'
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files'], 'Product source changed'
previous=ROOT/'.local/workdori-style-v1-20261119/previous-prototypes.json'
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

NOTES={
'N01':('홈',[
    ('중요 정보를 먼저 읽기','오늘 출고와 증빙 확인을 큰 제목으로 구분했습니다. 표 데이터는 18px, 행은 76px 이상입니다.'),
    ('상태와 선택을 따로 표시','진행은 파랑, 증빙 확인은 노랑, 완료는 초록, 취소는 회색입니다. ★ 긴급과 상태명은 그대로 표시합니다.'),
    ('노랑 경고 위에도 선택 유지','증빙 확인 행을 선택한 모습입니다. 노랑 배경을 지우지 않고 블루 테두리와 왼쪽 선을 겹쳐 표시합니다.')]),
'N02':('출고 조회',[
    ('월별·일별 범위가 명확하게','큰 범위 제목과 독립 목록을 유지했습니다. 현재 범위·건수는 16px로 읽기 쉽게 표시합니다.'),
    ('버튼과 입력창의 경계 강화','검색·거래처·상태 필터는 48px 높이를 목표로 정리했습니다. 비활성 버튼도 이름을 읽을 수 있습니다.'),
    ('조회 조건의 의미 유지','같은 조건으로 보기는 기본 체크입니다. 월·일 날짜는 독립, 검색은 공통이며 체크에 따른 날짜 연동은 여전히 보류입니다.')]),
'N05':('출고 등록',[
    ('입력칸과 항목명 구분','기본 정보와 상하차를 기존 그룹으로 유지했습니다. 입력 글자는 18px, 항목명은 16px입니다.'),
    ('품목 표의 열 정렬 유지','품목명·규격·수량·단위·단가·비고의 6열을 유지했습니다. 1·5·20행 모두 수량·단가는 오른쪽 정렬입니다.'),
    ('본문 스크롤과 저장 분리','운송 조건·메모는 같은 본문에서 이어집니다. 하단 취소·저장은 고정되고 미정 일정은 임의로 채우지 않습니다.')]),
'N08':('AJ 전표 목록',[
    ('목록과 읽기 전용 상세 분리','목록은 흰색 표, 상세는 보조 배경으로 표시했습니다. 긴 발송처·도착처는 툴팁과 상세에서 확인합니다.'),
    ('수량 수정의 주황 의미 보존','주황색은 원래의 40% 수량 수정 표시입니다. 선택해도 주황색을 유지하고 블루 선을 추가합니다.'),
    ('검수·실제 출고·마감 구분','전표 기재 수량과 사용자 검수, 실제 출고 확인, 전표 마감은 서로 다른 정보입니다. 저장 확인 절차를 유지합니다.')]),
'N10':('KPP 관리',[
    ('잔량 수치를 크게','전체 30장, 장소별 12장·18장을 32px로 표시했습니다. 기존 합성 수치와 의미는 그대로입니다.'),
    ('출고·회수·조정 분리 유지','장소별 잔량 / 출고 내역 / 회수 내역 / 수량 조정 이력을 명확한 탭으로 구분했습니다.'),
    ('수량 비교와 입력 위치 구분','잔량 헤더와 데이터는 오른쪽 정렬입니다. 고정 예시를 실제 자동 계산이나 실제 이동 확인으로 표현하지 않습니다.')]),
'N11':('마감·정산',[
    ('운송비·AJ 두 영역 유지','같은 기간 조건 아래 두 마감 영역을 나란히 표시합니다. 새로운 판매 영역이나 정산 규칙을 추가하지 않았습니다.'),
    ('숫자와 합계를 쉽게 비교','확정 운임·수량을 오른쪽 정렬하고 합계를 목록 아래 고정했습니다. 금액과 실제 지급·정산 완료를 구분합니다.'),
    ('사용 불가 기능도 읽기 가능','미연결 마감 버튼은 비활성 상태를 유지합니다. 회색 배경과 진한 보조 글씨로 이름을 알아볼 수 있습니다.')]),
'N12':('달력',[
    ('날짜 경계를 명확하게','날짜는 18px, 일정 제목은 16px로 구분했습니다. 월력 칸의 선을 진하게 하고 긴 제목은 툴팁에서 확인합니다.'),
    ('오늘과 선택 날짜 구분','19일은 오늘 문구와 밑줄, 20일은 선택 문구와 블루 테두리로 표시했습니다. 이전·다음 달 날짜는 보조 배경입니다.'),
    ('달력과 할 일 2:1 유지','두 영역의 비율을 유지했습니다. 할 일의 체크·수정·삭제를 넓은 조작 영역에 배치하고 목록은 독립 스크롤합니다.')]),
'N16':('거래처 관리',[
    ('검색과 등록 위치 통일','상단 검색창과 오른쪽 등록 버튼을 같은 크기 기준으로 정리했습니다. 목록·상세 위치는 기존 구조를 유지합니다.'),
    ('선택 상태를 확실하게','선택 행은 연한 블루 배경과 진한 블루 선을 사용합니다. 단순 호버는 회색 보조 배경으로 구분합니다.'),
    ('긴 거래처명과 주소 보존','목록은 줄바꿈·생략과 툴팁을 사용하고 오른쪽 상세에서 전체 내용을 확인합니다. 실제 기준정보는 읽거나 수정하지 않았습니다.')]),
}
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
start('WORKDORI / READABILITY FIRST','크게 읽고, 쉽게 구분하는 업무 화면','대표 8화면 · 고가시성 라이트 v1.0 · 2026.11.19 · 기준 1920 × 1080')
rect(48,937,1824,112,C['selected'])
text('세련됨보다 가독성, 장식보다 명확성',76,1000,34,True)
text('본문 18px · 보조 16px · 버튼·입력창 48px · 색상과 상태명 함께 표시',76,958,25)
for i,(code,(name,_)) in enumerate(NOTES.items()):
    x=48+(i%4)*461;y=586-(i//4)*322
    rect(x,y,441,297,'#FFFFFF',C['line'])
    image(OUT/'after'/f'{code}.png',x+10,y+43,421,237)
    text(code+'  '+name,x+16,y+16,23,True)
para('이 문서는 화면 디자인 검토 자료입니다. 업무 기능·저장 형식·실제 원문은 변경하지 않았습니다. 기존 다크 시제품은 비교용으로 보존했습니다.',60,215,1790,26)
text('다음 페이지: 디자인 기준 → 조작 예시 → 화면별 전후 비교와 전체 화면 → 검토 결과',60,86,24,color=C['helper']);footer()

# 02: tokens and measured contrast.
start('DESIGN RULES','글자·경계·상태의 공통 기준','색상의 역할을 통일하고, 비활성 상태에서도 이름을 읽을 수 있게 합니다.')
for i,(role,size,note) in enumerate([('화면 제목','28px','한눈에 위치 파악'),('영역 제목','22px','관련 정보 묶음'),('본문·표·버튼','18px','핵심 업무 정보'),('보조 안내','16px','작은 글씨 최소화')]):
    x=48+i*461;rect(x,851,441,191,'#FFFFFF',C['line']);text(role,x+24,995,25,True);text(size,x+24,927,48,True,C['blue']);text(note,x+24,881,23,color=C['helper'])
for i,(name,fg,bg) in enumerate(PAIRS[:11]):
    x=48+(i%4)*461;y=629-(i//4)*158
    rect(x,y,441,139,bg,C['line']);text(name,x+20,y+95,25,True,fg);text(fg+' / '+bg,x+20,y+59,21,color=fg);text(str(ratios[name])+':1',x+20,y+22,24,True,fg)
text('입력·버튼 경계 #718096 / 흰 배경: '+str(ratios['입력 경계'])+':1',48,239,25,True)
para('본문·보조·상태·주요 버튼의 지정 색상 대비는 모두 4.5:1 이상입니다. 선택은 블루 경계, 업무 상태는 배경·문구로 구분합니다. AJ 수량 수정의 주황 40%는 전용 의미로 유지합니다.',48,190,1800,25)
text('수치 검사는 지정 색상 기준입니다. 실제 모니터·시력·사용 편의성까지 검증한 결과는 아닙니다.',48,76,22,color=C['helper']);footer()

# 03: actual Qt component rendering and table examples.
start('COMPONENTS','어디서든 같은 조작 요소','입력 가능 / 읽기 전용 / 누락 오류 / 비활성 기능을 서로 다르게 표시합니다.')
image(OUT/'after/components.png',48,610,1824,456)
text('선택과 업무 상태를 겹쳐도 두 의미가 남습니다.',48,550,30,True)
for i,(code,box,caption) in enumerate([
    ('N01',(273,514,1242,592),'증빙 확인 노랑 + 선택 블루 선'),
    ('N08',(273,328,1287,465),'AJ 수량 수정 주황 40% + 선택 블루 선'),
    ('N16',(273,290,1125,425),'일반 행: 선택 블루 / 호버는 보조 회색')]):
    im=Image.open(OUT/'after'/f'{code}.png');im.crop(box).save(OUT/f'{code}-state-crop.png')
    x=48+i*615;rect(x,255,594,233,'#FFFFFF',C['line'])
    image(OUT/f'{code}-state-crop.png',x+14,315,566,145);para(caption,x+18,298,555,21)
para('주요 버튼은 블루 채움, 일반 버튼은 흰 배경과 진한 테두리, 삭제는 붉은 문구·배경을 사용합니다. 입력 포커스는 블루 선, 필수값 누락은 붉은 경계와 구체적인 이유를 함께 표시합니다.',48,208,1800,25)
text('체크·선택·취소·저장 등 기존 동작의 의미는 바꾸지 않았습니다.',48,86,24,color=C['helper']);footer()

# 04-19: exactly eight pairs and eight full captures.
for code,(name,notes) in NOTES.items():
    start(code+' / BEFORE & AFTER',name+' · 변경 전후 비교','같은 합성 자료와 같은 화면 구조를 기준으로 비교합니다. 전체 원본 크기는 다음 페이지에서 확인하세요.')
    for i,side in enumerate(('before','after')):
        x=48+i*932;text('변경 전 · 차콜 다크' if side=='before' else '변경 후 · 고가시성 라이트',x,1035,27,True)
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
para('8개 화면의 1920 × 1080 렌더링, 18px 표 데이터·50px 이상 헤더·48px 이상 버튼, 날짜 독립·빈 결과 안내, 6열 품목과 1·5·20행 정렬을 확인했습니다.',76,941,1768,27)
para('미저장 입력 유지, 구체적인 필수값 안내, AJ 저장 확인과 취소 시 입력 보존, 달력·할 일 2:1, 키보드의 거래처→회사 이동도 기존 시제품 동작으로 확인했습니다.',76,854,1768,27)
rect(48,452,892,275,C['selected']);text('실제 제품은 변경하지 않음',76,669,30,True,C['blue'])
para('제품 소스·모듈·빌드 스크립트 해시가 작업 전과 같습니다. 기존 시제품 파일은 그대로 두고 별도 폴더에 작성했습니다. DB와 네트워크 연결은 캡처 과정에서 차단했습니다.',76,620,836,26)
rect(980,452,892,275,C['warning_bg']);text('환경·사용자 검증은 아직 남음',1008,669,30,True,C['warning'])
para('Windows 실제 모니터 100%·125%·150%, 다른 PC, 어르신 실사용·시력 조건, 실제 키보드·IME 검증은 수행하지 않았습니다. Qt offscreen 배율 1의 렌더링입니다.',1008,620,836,26)
para('설계상 남은 확인: 큰 글자로 한 화면에 보이는 행 수가 줄어드는 정도, 작은 창에서의 배치, 긴 주소·제목의 툴팁 발견성은 사용자 검토가 필요합니다. 이번에는 대표 8개만 검토하며 OCR 내부 UI와 그 밖의 화면은 새 디자인 적용 대상으로 확정하지 않았습니다.',48,391,1800,28)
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
    'pdf':str(PDF),'prototype':'prototypes/workdori-readable-light-v1/app.py'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
