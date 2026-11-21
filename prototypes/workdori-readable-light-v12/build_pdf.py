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
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/"workdori-readable-light-v11"))
from grid_tokens import COLORS as C

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-readable-light-v12-20261119'
DEST=ROOT/'output/pdf/workdori-readable-light-v12-20261119';DEST.mkdir(parents=True,exist_ok=True)
PDF=DEST/'업무돌이_대표8화면_Pretendard_Lucide_v1.2_2026-11-19.pdf'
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
pdfmetrics.registerFont(TTFont('K',str(Path(__file__).parent/'assets/fonts/Pretendard-Regular.ttf')))
pdfmetrics.registerFont(TTFont('KB',str(Path(__file__).parent/'assets/fonts/Pretendard-Bold.ttf')))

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

sys.path.insert(0,str(Path(__file__).resolve().parent))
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
    text(f'{page:02d} / 23',1750,35,20,bold=True,color=C['helper']);c.showPage()
def image(path,x,y,w,h):c.drawImage(str(path),x,y,width=w,height=h,preserveAspectRatio=True,anchor='c',mask='auto')

# 01: opening overview. Small previews are only a map; each screen also has a full page.
start('WORKDORI / READABILITY FIRST','한글은 선명하게, 조작은 같은 아이콘으로','대표 8화면 · 고가시성 라이트 v1.2 · 2026.11.19 · 기준 1920 × 1080')
rect(48,937,1824,112,C['selected'])
text('Pretendard 1.3.9 + Lucide 1.75.0',76,1000,34,True)
text('400 / 600 / 700 실제 글꼴 내장 · tnum 숫자 · SVG와 한글 이름 함께 표시',76,958,25)
for i,(code,(name,_)) in enumerate(NOTES.items()):
    x=48+(i%4)*461;y=586-(i//4)*322
    rect(x,y,441,297,'#FFFFFF',C['line'])
    image(OUT/'after'/f'{code}.png',x+10,y+43,421,237)
    text(code+'  '+name,x+16,y+16,23,True)
para('이 문서는 화면 디자인 검토 자료입니다. 업무 기능·저장 형식·실제 원문은 변경하지 않았습니다. 기존 라이트 v1.1 시제품은 비교용으로 보존했습니다.',60,215,1790,26)
text('다음 페이지: 디자인 기준 → 조작 예시 → 화면별 전후 비교와 전체 화면 → 검토 결과',60,86,24,color=C['helper']);footer()

# 02: actual bundled-font specimen.
start('TYPOGRAPHY','Pretendard · 설치 없이 표시하는 글꼴','공식 1.3.9 배포본의 Regular 400 / Semibold 600 / Bold 700을 그대로 내장했습니다.')
image(OUT/'after/font-board.png',48,460,1824,592.8)
rect(48,198,1824,207,C['selected'])
text('기존 기준 유지: 본문·표 18px / 보조 16px 이상 / 화면 제목 28px',76,349,31,True)
para('OpenType tnum을 명시적으로 켰고, 0~9가 각 굵기 안에서 같은 폭으로 표시되는지 확인했습니다. 선택과 일반 행은 같은 줄바꿈·생략·텍스트 배치를 사용합니다. 글꼴 원본은 변환·개명·편집하지 않았습니다.',76,303,1768,27)
text('같은 18px라도 글꼴의 자면·행간은 다릅니다. 실제 모니터에서의 읽기 편의성은 추가 확인이 필요합니다.',48,113,24,color=C['helper']);footer()

# 03: actual Lucide vector specimens.
start('ICONS','Lucide · 기능마다 같은 SVG 아이콘','일반 24px / 기본 선 2 · 작은 도움말·검색 18px / 선 2.5 · 기존 상태 색상 유지')
image(OUT/'after/icon-board.png',48,340,1824,684)
rect(48,128,1824,155,'#FFFFFF',C['line'])
para('저장·취소·삭제 등 중요한 동작에는 한글 이름을 함께 표시합니다. 아이콘만 보고 조작하도록 바꾸지 않았습니다. SVG는 필요한 크기에 맞춰 다시 그리며, 기존 버튼의 동작·활성 조건과 색상의 의미를 유지합니다.',76,244,1768,28)
text('기본 탐색: 홈 / 출고 / 파레트 / 일정 / 기준정보  ·  작은 보조 아이콘: 도움말 / 검색',48,81,23,color=C['helper']);footer()

# 04-19: exactly eight pairs and eight full captures.
for code,(name,notes) in NOTES.items():
    start(code+' / BEFORE & AFTER',name+' · 변경 전후 비교','같은 합성 자료와 같은 화면 구조를 기준으로 비교합니다. 전체 원본 크기는 다음 페이지에서 확인하세요.')
    for i,side in enumerate(('before','after')):
        x=48+i*932;text('변경 전 · 맑은 고딕 v1.1' if side=='before' else '변경 후 · Pretendard + Lucide v1.2',x,1035,27,True)
        rect(x,505,892,504,'#FFFFFF',C['line'],0);image(OUT/side/f'{code}.png',x+2,507,888,500)
    for i,(head,body) in enumerate(notes):
        x=48+i*615;rect(x,148,594,294,'#FFFFFF',C['line']);para(head,x+24,405,546,28,bold=True);para(body,x+24,345,546,25)
    text('보존: 기존 정보·업무 상태·사용자 확인 절차 · 실제 저장 기능 미연결',48,89,23,color=C['helper']);footer()
    start(code+' / FULL SCREEN',name+' · 1920 × 1080 전체 화면')
    image(OUT/'after'/f'{code}.png',36,96,1848,1039.5)
    footer()

# 20: pinned versions, official sources and redistribution notices.
start('ASSETS & LICENSES','내장 자료·버전·재배포 고지','실행 중 다운로드나 PC 글꼴 설치 없이, 시제품 전용 Qt 리소스 묶음에서 읽습니다.')
rect(48,685,892,363,'#FFFFFF',C['line']);text('Pretendard 1.3.9',76,990,35,True)
para('SIL Open Font License 1.1. 상용 소프트웨어에 포함·내장·재배포할 수 있으며 저작권과 라이선스 고지를 함께 보관합니다. 글꼴만 단독 판매하지 않으며 수정판에는 예약 이름 조건이 적용됩니다.',76,931,836,26)
para('이 시제품은 원본 TTF 400·600·700을 변경하지 않았습니다. 예약 이름 Pretendard와 전체 OFL 고지를 함께 보관합니다.',76,779,836,25)
rect(980,685,892,363,'#FFFFFF',C['line']);text('Lucide 1.75.0',1008,990,35,True)
para('ISC 라이선스이며 Feather 유래 아이콘의 MIT 고지도 포함합니다. 배포할 때 원래 저작권·허가·면책 고지를 보존합니다. 필요한 SVG 30개만 포함했습니다.',1008,931,836,26)
para('원본 SVG는 그대로 보관합니다. 화면에서는 색상·선 두께를 지정하고, 체크·화살표 2개는 색상만 바꾼 Qt 표시용 사본을 사용합니다.',1008,779,836,25)
text('공식 출처',48,616,29,True)
links=[('Pretendard 배포','https://github.com/orioncactus/pretendard/releases/tag/v1.3.9'),('Pretendard OFL','https://github.com/orioncactus/pretendard/blob/v1.3.9/LICENSE'),('Lucide 배포','https://github.com/lucide-icons/lucide/releases/tag/1.75.0'),('Lucide ISC / MIT','https://github.com/lucide-icons/lucide/blob/1.75.0/LICENSE')]
for i,(label,url) in enumerate(links):
    y=563-i*52;text(label,48,y,24,True);text(url,344,y,24,color=C['blue']);c.linkURL(url,(344,y-4,1850,y+28),relative=0)
para('내장 검증: Pretendard가 설치되지 않은 이 환경에서 3개 굵기와 한글·영문·기호의 실제 글리프를 확인했습니다. 원본 자산 해시, 공식 패키지 무결성, 버전·커밋, 라이선스 원문을 별도 파일로 남겼습니다.',48,307,1800,28)
text('자료 묶음: assets/design-system.rcc + THIRD-PARTY-NOTICES.txt + licenses/  ·  제품 EXE 빌드 없음',48,120,24,color=C['helper']);footer()

# 21-22: fixed-canvas constraints, not a claim of physical Windows validation.
for percent in (125,150):
    logical=(1536,864) if percent==125 else (1280,720)
    start('QT SCALE SIMULATION',str(percent)+'% 모사 · 스크롤과 공간 제약',f'FHD 1920 × 1080을 가정한 논리 창 {logical[0]} × {logical[1]} · 실제 Windows 모니터 검증 아님')
    for i,(name,caption) in enumerate([('N05-viewport-start.png','스크롤 전 · 전체 캔버스는 창보다 큼'),('N05-viewport-actions.png','스크롤 후 · 저장·취소 접근 확인')]):
        x=48+i*932;text(caption,x,1035,27,True);image(OUT/'scales'/str(percent)/name,x,505,892,501.75)
    for i,(head,body) in enumerate([('문자·아이콘 렌더링','8개 화면과 혼합 문구를 Qt 배율로 검사했습니다. 숫자 폭·선택 배치와 SVG 배율 렌더링을 확인했습니다.'),('공간 제약은 별도 표시','1920 × 1080 고정 캔버스를 유지했으므로 화면 전체가 한 번에 맞는 반응형 배치는 아닙니다. 가로·세로 스크롤이 필요합니다.'),('통과와 미검증 구분','스크롤 후 저장 접근은 확인했습니다. 실제 Windows 배율·다른 PC·어르신 사용성은 미검증이며 공간 제약을 해소한 것으로 보고하지 않습니다.')]):
        x=48+i*615;rect(x,139,594,306,'#FFFFFF',C['line']);para(head,x+24,408,546,28,bold=True);para(body,x+24,349,546,25)
    text('후속 제안: 실제 제품 적용 전에 창 폭별 재배치를 별도 UI 단계에서 검토 · 이번에는 변경하지 않음',48,85,23,color=C['helper']);footer()

# 20: measured scope vs unverified environments.
start('REVIEW RESULTS','확인한 것과 남은 검증','이 자료는 대표 화면의 디자인 검토이며 실제 업무 프로그램의 적용·배포 보고서가 아닙니다.')
rect(48,769,1824,277,'#FFFFFF',C['line'])
text('자동 확인 '+str(test['passed'])+'항목 통과 / 실패 0개',76,987,34,True,C['success'])
para('8개 화면, 내장 글꼴 400·600·700, tnum 숫자 폭, 혼합 글리프, SVG·자산 무결성과 기존 입력 동작을 확인했습니다. 항목 수는 업무 기능 개수가 아닙니다.',76,941,1768,27)
para('Qt 100%·125%·150% 모사에서 같은 검사를 각 56항목 확인했습니다. 기준 혼합 문구는 모두 2줄이며 표의 줄바꿈은 동일했습니다. 공간 제약은 통과와 별도로 기록했습니다.',76,854,1768,27)
rect(48,452,892,275,C['selected']);text('실제 제품은 변경하지 않음',76,669,30,True,C['blue'])
para('제품 소스·모듈·빌드 스크립트 해시가 작업 전과 같습니다. 기존 시제품 파일은 그대로 두고 별도 폴더에 작성했습니다. DB와 네트워크 연결은 캡처 과정에서 차단했습니다.',76,620,836,26)
rect(980,452,892,275,C['warning_bg']);text('환경·사용자 검증은 아직 남음',1008,669,30,True,C['warning'])
para('Windows 실제 모니터 100%·125%·150%, 다른 PC, 어르신 실사용·시력 조건, 실제 키보드·IME 검증은 수행하지 않았습니다. Qt offscreen 배율 모사만 확인했습니다.',1008,620,836,26)
para('남은 검토: 고정 캔버스는 고배율 창에서 스크롤이 필요합니다. 선택 흔들림을 막기 위해 굵은 글자 폭을 예약하므로 일부 긴 이름이 일찍 생략될 수 있습니다. 원문·전체 값은 툴팁·상세에서 유지합니다. 창 폭별 재배치와 실제 모니터 가독성은 승인 후 별도 검토가 필요합니다.',48,391,1800,28)
text('승인 후 다음 단계: 대표 화면 조정 → 나머지 화면 검토 → 제품 적용 여부 별도 결정',48,156,29,True)
text('새 EXE 빌드·실제 업무 DB·원문·개인 설정·저장 형식 변경: 수행하지 않음',48,91,25,color=C['helper']);footer()
assert page==23
c.save()

# Eight unchanged full-resolution captures can also be reviewed individually.
overview=Image.new('RGB',(1920,750),'#F8FAFC');draw=ImageDraw.Draw(overview)
font=ImageFont.truetype(str(Path(__file__).parent/'assets/fonts/Pretendard-Bold.ttf'),23)
for i,(code,(name,_)) in enumerate(NOTES.items()):
    x=16+i%4*480;y=16+i//4*370
    im=Image.open(OUT/'after'/f'{code}.png').resize((464,261));overview.paste(im,(x,y));draw.text((x,y+275),code+' '+name,font=font,fill=C['text'])
overview.save(OUT/'overview.png')
summary={'screens':list(NOTES),'pdf_pages':23,'qt_checks_passed':test['passed'],'qt_checks_failed':0,
    'source_manifest_unchanged':True,'previous_prototype_hashes_unchanged':previous_ok,
    'contrast_ratios':ratios,'qt_scale_simulation':{'100':56,'125':56,'150':56},'space_constraints':'fixed reference canvas requires scrolling','physical_dpi_verified':False,'user_usability_verified':False,'actual_product_modified':False,
    'pdf':str(PDF),'prototype':'prototypes/workdori-readable-light-v12/app.py'}
(OUT/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
