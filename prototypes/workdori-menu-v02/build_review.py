"""Package reviewed synthetic prototype screenshots; never imports product code."""
from pathlib import Path
import html
import json
import hashlib
import zipfile
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/design/workdori-menu-v02-1080-20261119'
SHOTS = OUT / 'screens-final'
PDF_DIR = ROOT / 'output/pdf/workdori-menu-v02-1080-20261119'
PDF_DIR.mkdir(parents=True, exist_ok=True)
PDF = PDF_DIR / '업무돌이_UI구성안_v0.2_1920x1080_검토본_2026-11-19.pdf'
result = json.loads((SHOTS / 'result.json').read_text(encoding='utf-8'))
assert result['passed'] and len(result['shots']) == 34
shots = result['shots']
checks = result['checks']
reference = Path('C:/Users/unicr/OneDrive/문서/ChatGPT/업무돌이/output/design/업무돌이_메뉴구조_화면구성안_v0.2_2026-11-19.pdf')
refhash = hashlib.sha256(reference.read_bytes()).hexdigest()

def notes(shot):
    key = shot['name']
    if 'shipping-separate' in key:
        return '월과 일은 기본 분리합니다. 연동 중 수동 월 이동의 우선순위는 미확정입니다.'
    if 'editor' in key or 'save-failure' in key:
        return '넓은 본문 편집과 입력 보호의 UI 예시입니다. 실제 DB 저장은 연결하지 않았습니다.'
    if 'closing' in key:
        return '가로 3영역과 하단 고정 합계입니다. 금액·수량은 합성 예시이며 정산 기능은 미연결입니다.'
    if 'calendar' in key:
        return '달력 : 할 일 = 2 : 1입니다. 완료 체크는 시제품 메모리 안에서만 바뀝니다.'
    if 'aj' in key or 'kpp' in key:
        return '문서 기재·검수·실제 출고·마감은 구분합니다. AJ/KPP 업무 기능은 구현하지 않았습니다.'
    return '합성 자료를 사용한 UI 검토 화면입니다. 실제 저장·OCR·외부 연동은 연결하지 않았습니다.'

data = [{**s, 'note': notes(s), 'id': f'N{i:02d}'} for i,s in enumerate(shots,1)]
payload = json.dumps(data, ensure_ascii=False).replace('<','\\u003c')
gallery = r'''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>업무돌이 v0.2 UI 검토</title><style>
*{box-sizing:border-box}body{margin:0;background:#171b23;color:#f1f3f8;font:15px 'Malgun Gothic',sans-serif}header{height:94px;padding:16px 24px;background:#222733;border-bottom:1px solid #455063}h1{font-size:22px;margin:0 0 7px}small{color:#bec8d9}main{display:flex;height:calc(100vh - 94px)}nav{width:310px;flex-shrink:0;padding:12px;overflow:auto;background:#222733}nav button{width:100%;text-align:left;margin:3px 0;padding:11px;border:1px solid transparent;background:none;color:#f1f3f8;border-radius:6px;cursor:pointer}nav button[aria-current=true]{background:#2d4366;border-color:#699bf7}.tools{position:sticky;top:0;background:#222733;padding-bottom:10px;display:flex;gap:5px}button,select{font:inherit}select,.tools button{background:#303846;color:#f1f3f8;border:1px solid #56647a;padding:7px;border-radius:5px}section{flex:1;min-width:0;overflow:auto;padding:20px}.caption{margin-bottom:15px}.caption h2{font-size:23px;margin:0 0 8px}.caption p{color:#c3cbd9;line-height:1.7;margin:7px 0}.view{overflow:auto;border:1px solid #455063;background:#10141b;min-height:300px}.view img{display:block;width:100%;height:auto}.view.actual img{width:auto;max-width:none}.dialog img{max-width:720px;margin:40px auto}a{color:#8db6ff}.count{margin:8px;font-size:12px;color:#bec8d9}@media(max-width:780px){nav{width:200px}header{height:120px}main{height:calc(100vh - 120px)}section{padding:10px}}
</style><header><h1>업무돌이 · 메뉴·화면 구성안 v0.2</h1><small>UI 검토 전용 · 합성 자료 · 제품·DB·정식 EXE 변경 없음 · 기준 1920 × 1080</small></header>
<main><nav><div class="tools"><select id="theme" aria-label="테마별 보기"><option value="all">전체</option><option value="dark">다크</option><option value="light">라이트</option></select><button id="zoom">원본 크기</button></div><p class="count">34개 화면 / N01-N34</p><div id="list"></div></nav>
<section><div class="caption"><h2 id="title"></h2><small id="ref"></small><p id="note"></p><small>목록을 누르면 화면을 바꿉니다. 이 뷰어는 업무 기능을 실행하지 않습니다.</small></div><div id="view" class="view"><img id="screen" alt=""></div></section></main>
<script>const data=PAYLOAD;let current=0;const $=id=>document.getElementById(id);function select(i){current=i;const s=data[i];$('title').textContent=s.id+' · '+s.title;$('ref').textContent=(s.theme==='dark'?'다크':'라이트')+' / '+s.size.join(' × ')+(s.reference_page?' / 기준 문서 '+s.reference_page+'쪽':' / 다크 배치와 같은 구조');$('note').textContent=s.note;$('screen').src='screens-final/'+s.file;$('screen').alt=s.title;$('view').classList.toggle('dialog',s.size[0]<1000);document.querySelectorAll('#list button').forEach(b=>b.setAttribute('aria-current',String(+b.dataset.i===i)))}function list(){const t=$('theme').value;$('list').replaceChildren();data.forEach((s,i)=>{if(t!=='all'&&t!==s.theme)return;const b=document.createElement('button');b.textContent=s.id+' '+s.title;b.dataset.i=i;b.onclick=()=>select(i);$('list').append(b)});if(t!=='all'&&data[current].theme!==t)current=data.findIndex(s=>s.theme===t);select(current)}$('theme').onchange=list;$('zoom').onclick=()=>{const actual=$('view').classList.toggle('actual');$('zoom').textContent=actual?'폭에 맞춤':'원본 크기'};list();</script></html>'''.replace('PAYLOAD',payload)
(OUT / 'index.html').write_text(gallery, encoding='utf-8')

pdfmetrics.registerFont(TTFont('K','C:/Windows/Fonts/malgun.ttf'))
pdfmetrics.registerFont(TTFont('KB','C:/Windows/Fonts/malgunbd.ttf'))
W,H=1190,1180
c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 메뉴·화면 구성안 v0.2 - UI 검토본')
c.setAuthor('업무돌이 UI 검토')
def txt(x,y,text,size=16,bold=False,color='#344157'):
    c.setFillColor(color);c.setFont('KB' if bold else 'K',size);c.drawString(x,y,text)
def base(n,title,sub):
    c.setFillColorRGB(.97,.98,1);c.rect(0,0,W,H,fill=1,stroke=0)
    txt(40,H-47,'WORKDORI  /  UI REVIEW  /  v0.2',13,True,'#416fa7')
    txt(40,H-88,title,26,True);txt(40,H-117,sub,13)
    c.setStrokeColorRGB(.78,.82,.89);c.line(40,50,W-40,50)
    txt(40,27,'2026.11.19  ·  UI 시제품 / 합성 자료 / 실제 업무 기능 미연결',11)
    txt(W-95,27,f'{n:02d} / 36',11)

base(1,'업무돌이 메뉴와 화면을 다시 맞추다','기준 문서 v0.2 / 실제 제품 적용 전 화면·동선 검토')
txt(40,990,'7개 업무 메뉴 + 하단 설정',23,True)
txt(40,954,'홈 / 출고 / 문서 인식 / 파레트 / 마감·정산 / 일정·업무 / 기준정보',17)
txt(40,917,'출고: 월별 + 일별   ·   마감: 가로 3영역   ·   달력·할 일: 2 : 1',17)
c.drawImage(str(SHOTS/shots[0]['file']),40,180,width=1110,height=624.375)
txt(40,82,'이 문서는 제품 구현 완료 보고가 아닙니다. 새 업무 기능·저장 형식·정식 EXE를 변경하지 않았습니다.',13)
c.showPage()

base(2,'검토 범위와 화면 찾기','고정 1920 × 1080 기준. 작은 화면은 시제품 바깥 스크롤로 확인합니다.')
for y,line in zip((1005,973,941,909,877),(
    '반영: 7개 메뉴 / 출고 월·일 조회와 상세 탭 / 넓은 편집 / 마감 3열 / 달력·할 일 2:1',
    '보존 경계: 원문·업무 DB·설정·제품 코드·배포 EXE는 변경하지 않음',
    '배치 제안: 홈 5:3, 출고 5:4 비율 및 글자·여백은 시제품 선택값이며 추가 조정 가능',
    '미확정: 연동 중 수동 월 이동 우선순위. 현재 데모에서는 해당 조작을 보류',
    '검사: UI 동작·화면 크기 검사 통과. 실제 저장·OCR·정산·실물 모니터·Windows DPI·업무 회귀는 미검증')):
    txt(40,y,line,15)
txt(40,821,'화면 목차  /  PDF 3쪽부터 한 화면씩',19,True)
for i,s in enumerate(data):
    col=i//17; row=i%17
    title=s['title'];size=13
    while pdfmetrics.stringWidth(title,'K',size)>430:size-=.5
    txt(40+col*565,781-row*34,s['id'],12,True,'#416fa7')
    txt(91+col*565,781-row*34,title,size)
txt(40,137,'원본 기준: 업무돌이_메뉴구조_화면구성안_v0.2_2026-11-19.pdf (16쪽)',13)
txt(40,109,'UI 저장·완료 체크는 메모리 전용이며 실제 제품의 영구 저장 계층을 대체하지 않습니다.',13,True)
c.showPage()

H=860
c.setPageSize((W,H))
for i,s in enumerate(data,3):
    ref=f"기준 문서 {s['reference_page']}쪽" if s['reference_page'] else '같은 배치의 라이트 테마'
    base(i,s['id']+'  '+s['title'],ref+'  /  '+s['theme']+'  /  '+str(s['size'][0])+' × '+str(s['size'][1]))
    iw,ih=s['size'];scale=min(1110/iw,659/ih)
    if iw<1000:scale=min(scale,1.3)
    sw,sh=iw*scale,ih*scale
    c.drawImage(str(SHOTS/s['file']),(W-sw)/2,101+(659-sh)/2,width=sw,height=sh)
    txt(40,73,notes(s),13)
    c.showPage()
c.save()

readme='''업무돌이 메뉴·화면 구성안 v0.2 - UI 검토 묶음

1. 압축을 새 폴더에 풀고 index.html을 더블 클릭합니다.
2. 왼쪽 화면 목록에서 이동합니다. 다크·라이트와 폭 맞춤·원본 크기를 비교할 수 있습니다.
3. PDF는 화면별 검토본입니다. N01-N34는 이 시제품의 화면 번호입니다.

실제 제품과 연결되지 않은 UI 시제품입니다. 모든 표시 자료는 합성입니다.
업무 DB·사용자 원문·개인 설정·제품 EXE·OCR 모델은 포함하지 않았습니다.
백업·복원·OCR·업무 저장·메시지 복사 등의 버튼은 실행 기능이 연결되지 않았습니다.
기준 화면 1920×1080. 작은 화면의 별도 재배치와 실제 Windows 200% 배율은 검증하지 않았습니다.
연동 중 수동 월 이동의 우선순위는 미확정이며, 데모에서는 조작을 보류합니다.
제품 적용 및 새 저장 구조 개발은 이 검토 묶음의 범위가 아닙니다.
'''
(OUT/'먼저읽기.txt').write_text(readme,encoding='utf-8-sig')

# Contact sheet for visual QA of every final screenshot.
font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',17)
sheet=Image.new('RGB',(1600,9*378),'#e9edf5');d=ImageDraw.Draw(sheet)
for i,s in enumerate(data):
    x=(i%4)*400;y=(i//4)*378
    im=Image.open(SHOTS/s['file']).convert('RGB');im.thumbnail((388,340))
    sheet.paste(im,(x+(400-im.width)//2,y+30));d.text((x+8,y+5),s['id']+' '+s['title'][:21],fill='#1b2639',font=font)
sheet.save(OUT/'overview.png')
report={'screens':len(shots),'checks':len(checks),'passed':all(x['passed'] for x in checks),'reference_sha256':refhash,'pdf':str(PDF),'scope':'UI prototype only; production unchanged; no database used'}
(OUT/'review-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
ZIP=OUT/'업무돌이_UI시안_v0.2_1920x1080_검토묶음_2026-11-19.zip'
with zipfile.ZipFile(ZIP,'x',zipfile.ZIP_DEFLATED) as z:
    for name in ('index.html','먼저읽기.txt','review-summary.json','overview.png'):
        z.write(OUT/name,name)
    for s in shots:z.write(SHOTS/s['file'],'screens-final/'+s['file'])
    z.write(PDF,PDF.name)
with zipfile.ZipFile(ZIP) as z:assert z.testzip() is None
print(json.dumps({**report,'zip':str(ZIP)},ensure_ascii=False,indent=2))
