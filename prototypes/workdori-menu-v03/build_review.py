"""Create the UI review book/gallery from verified synthetic Qt captures."""
from pathlib import Path
import json,hashlib,sys,shutil,zipfile
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image,ImageDraw,ImageFont
from review_data import CHANGES,DECISIONS

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-uiux-round1-20261119'
CAP=OUT/'screens-final'
PDF_DIR=ROOT/'output/pdf/workdori-uiux-round1-20261119';PDF_DIR.mkdir(parents=True,exist_ok=True)
PDF=PDF_DIR/'업무돌이_UIUX_1차수정_전후비교_1920x1080_2026-11-19.pdf'
TMP=ROOT/'.local/menu-ui-v03-20261119'
result=json.loads((CAP/'result.json').read_text(encoding='utf-8'));assert result['passed']
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((TMP/'baseline.json').read_text(encoding='utf-8')),'Product source changed during UI task'
previous=ROOT/'prototypes/workdori-menu-v02'
before_hash=json.loads((TMP/'prototype-baseline.json').read_text(encoding='utf-8'))
assert before_hash=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in previous.glob('*.py')},'Previous prototype changed'
old_dir=ROOT/'output/design/workdori-menu-v02-1080-20261119/screens-final'
old=json.loads((old_dir/'result.json').read_text(encoding='utf-8'))['shots']
(OUT/'before').mkdir(exist_ok=True);(OUT/'after').mkdir(exist_ok=True)
for i in range(29):shutil.copyfile(old_dir/old[i]['file'],OUT/'before'/f'N{i+1:02d}.png')
shots=[]
for s in result['shots']:
    shutil.copyfile(CAP/s['file'],OUT/'after'/s['file'])
    title,change,note=CHANGES[s['number']]
    shots.append({**s,'after':'after/'+s['file'],'before':'before/'+s['number']+'.png','change':change,'note':note})
primary=[]
for number in CHANGES:primary.append(next(s for s in shots if s['number']==number))
variants=[s for s in shots if s not in primary]

payload=json.dumps(shots,ensure_ascii=False).replace('<','\\u003c')
html='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>업무돌이 UI/UX 1차 수정 비교</title>
<style>*{box-sizing:border-box}body{margin:0;background:#171b23;color:#f1f3f8;font:15px 'Malgun Gothic',sans-serif}header{padding:17px 24px;background:#222733;border-bottom:1px solid #414d60}h1{font-size:23px;margin:0 0 8px}small{color:#b2bdcf}main{display:flex;height:calc(100vh - 100px)}nav{width:300px;flex-shrink:0;overflow:auto;background:#222733;padding:10px}nav button{display:block;text-align:left;width:100%;background:none;border:1px solid transparent;color:#f1f3f8;font:inherit;padding:11px;border-radius:5px;margin:3px 0;cursor:pointer}nav button[aria-current=true]{background:#283f64;border-color:#699bf7}section{flex:1;min-width:0;overflow:auto;padding:22px}.tools{display:flex;gap:9px;margin-bottom:15px}select,button{font:inherit}.tools button,select{padding:8px;background:#303846;color:#f1f3f8;border:1px solid #526079;border-radius:5px}h2{margin:7px 0;font-size:23px}p{line-height:1.7;margin:6px 0}.note{color:#b2bdcf}.badge{display:inline-block;background:#283f64;border:1px solid #699bf7;border-radius:4px;padding:4px 9px}.views{display:flex;gap:16px;align-items:flex-start}.pane{min-width:0;flex:1}.pane img{display:block;width:100%;height:auto;background:#11151d;border:1px solid #414d60}.pane strong{display:block;padding:10px 0}.actual{overflow:auto}.actual img{width:auto;max-width:none}.hide{display:none}a{color:#8db6ff}.banner{padding:10px 12px;background:#222a36;border-left:3px solid #699bf7;margin:12px 0}@media(max-width:900px){nav{width:210px}.views{display:block}.pane{margin-bottom:15px}section{padding:12px}}</style>
<header><h1>업무돌이 · UI/UX 1차 수정</h1><small>1920 × 1080 · 합성 시제품 · N01~N29 · N04 보류 / N22·N23 유지 / 라이트 보류</small></header>
<main><nav id="list"></nav><section><div class="tools"><select id="mode"><option value="after">수정 후</option><option value="compare">전후 나란히</option></select><button id="zoom">원본 크기</button><a href="PDF_NAME">PDF 검토본</a></div><span class="badge" id="status"></span><h2 id="title"></h2><p id="change"></p><p id="note" class="note"></p><div class="banner">이 페이지는 화면 이미지 비교용입니다. 실제 버튼 조작은 별도 Qt 시제품에서 합니다. 업무 DB·설정·EXE는 변경하지 않았습니다.</div><div class="views"><div class="pane hide" id="beforePane"><strong>수정 전 · v0.2</strong><img id="before" alt="수정 전"></div><div class="pane" id="afterPane"><strong>수정 후 · UI 검토 제안</strong><img id="after" alt="수정 후"></div></div></section></main>
<script>const data=PAYLOAD;const $=id=>document.getElementById(id);let selected=0;function select(i){selected=i;const s=data[i];$('title').textContent=s.name+' · '+s.title;$('change').textContent=s.change;$('note').textContent=s.note;$('before').src=s.before;$('after').src=s.after;$('status').textContent=s.scope==='deferred'?'이번 최종 검토 보류':s.scope==='preserved'?'기존 UI 유지':s.scope==='proposal'?'역할·배치 검토 제안':'수정 시안 · 최종 승인 전';document.querySelectorAll('nav button').forEach((b,j)=>b.setAttribute('aria-current',String(i===j)))}data.forEach((s,i)=>{const b=document.createElement('button');b.textContent=s.name+' '+s.title;b.onclick=()=>select(i);$('list').append(b)});$('mode').onchange=()=>{$('beforePane').classList.toggle('hide',$('mode').value!=='compare')};$('zoom').onclick=()=>{const a=$('afterPane').classList.toggle('actual');$('beforePane').classList.toggle('actual',a);$('zoom').textContent=a?'폭에 맞춤':'원본 크기'};select(0);</script></html>'''.replace('PAYLOAD',payload).replace('PDF_NAME',PDF.name)
(OUT/'index.html').write_text(html,encoding='utf-8')

pdfmetrics.registerFont(TTFont('K','C:/Windows/Fonts/malgun.ttf'));pdfmetrics.registerFont(TTFont('KB','C:/Windows/Fonts/malgunbd.ttf'))
W,H=1190,1700;count=4+len(primary)+len(variants);c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 UI/UX 1차 수정 - 전후 비교');c.setAuthor('업무돌이 UI 검토')
page=0
def text(x,y,s,size=17,bold=False,color='#25334a'):
    c.setFont('KB' if bold else 'K',size);c.setFillColor(color);c.drawString(x,y,s)
def wrap(s,width,size=17):
    lines=[];line=''
    for char in s:
        if char=='\n':lines.append(line);line='';continue
        if pdfmetrics.stringWidth(line+char,'K',size)>width:lines.append(line);line=char
        else:line+=char
    return lines+[line] if line else lines
def paragraph(s,y,size=17,width=1100,x=45):
    for line in wrap(s,width,size):text(x,y,line,size);y-=size*1.55
    return y
def base(title,sub='다크 · 1920 × 1080 · 합성 자료 · 실제 업무 기능 미연결'):
    global page
    page+=1;c.setFillColorRGB(.97,.98,1);c.rect(0,0,W,H,fill=1,stroke=0)
    text(45,H-45,'WORKDORI / UI-UX REVIEW / ROUND 1',14,True,'#426fa5')
    text(45,H-89,title,27,True);text(45,H-123,sub,15)
    c.setStrokeColorRGB(.78,.82,.88);c.line(45,58,W-45,58)
    text(45,30,'2026.11.19 · 제품 코드 / DB / 원문 / 설정 / 정식 EXE 변경 없음',12)
    text(W-130,30,f'{page:02d} / {count:02d}',12)
def picture(path,x,y,width,height):
    im=Image.open(path);iw,ih=im.size;scale=min(width/iw,height/ih)
    if iw<1000:scale=min(scale,1.4)
    sw,sh=iw*scale,ih*scale;c.drawImage(str(path),x+(width-sw)/2,y+(height-sh)/2,width=sw,height=sh)

base('업무돌이 UI/UX 1차 수정 검토본','기준 v0.2 · 사용자 지시 N01~N29 반영 · 디자인 최종 승인 전')
y=H-205
for s in ('화면을 더 쉽게 읽고, 입력을 잃지 않으며, 처리 목적이 분명하게 보이도록 조정했습니다.',
          '출고 그룹 입력 / 간결한 미저장 확인 / AJ·KPP 분리 / 마감 2영역 / 일정 재배치',
          '39개 캡처와 화면 번호별 전후 비교를 포함합니다. 모든 데이터는 가상입니다.'):
    y=paragraph(s,y,21)-16
picture(OUT/'after/N01.png',45,550,1100,620)
y=440
for s in ('확인: UI 단언 169개 통과(화면 저장·크기·버튼 위치 검사 포함).',
          'N22·N23: 이전 시제품과 전체 렌더링 동일. N04와 라이트 N30~N34는 보류.',
          '실제 저장·OCR·업무 판정·반복 계산·백업 복원·실제 Windows DPI는 미검증.',
          '눌러보는 Qt 시제품은 같은 작업 폴더의 UI시제품_실행.cmd로 엽니다.',
          '비교 HTML과 ZIP은 이미지 검토용이며 Python 없는 실행 배포판이 아닙니다.'):
    y=paragraph(s,y,18)-16
c.showPage()

items=list(CHANGES.items())
for part,(start,end) in enumerate(((0,15),(15,29)),1):
    base(f'화면 번호별 수정 내역 {part} / 2')
    y=H-175
    for number,(title,change,note) in items[start:end]:
        text(45,y,number,18,True,'#426fa5');text(120,y,title,19,True)
        y=paragraph(change,y-29,16,width=1010,x=120)-27
    c.showPage()

base('조작 가능 범위와 남은 결정')
y=H-185
for title,body in (
('실제로 눌러볼 수 있음','메뉴·목록·상세 전환, 합성 검색, 독립 월·일 날짜, 품목 셀 입력·추가·삭제, 미저장 두 선택과 ×, 필수 누락 안내, AJ 저장 확인, 할 일 조작, 가상 코멘트 저장·이동 보호.'),
('메모리 저장만 연결','출고 입력, AJ, 거래처·제품 입력, 일정 표시와 코멘트는 시제품 실행 중에만 유지됩니다. 종료 후 실제 DB 복원·저장 기능이 아닙니다.'),
('안내/시연만 연결','OCR·스캔, 실제 파일 선택, KPP 잔량 계산, 라벨 계산, 요청문 복사/전송, 배차·증빙·마감 완료, 자동 실행·단축키 등록, 실제 백업/복원은 실행하지 않습니다.'),
('N24 · 배차 현황 역할 제안','여러 출고의 대기·접수 상태와 일정을 비교해 처리할 한 건을 찾는 목록입니다. 선택 건의 요청문·확정 정보 처리는 기존 출고 상세 배차 탭에 둡니다.'),
('N25 · 증빙 검수 역할 제안','여러 건의 미첨부·미검수 사유를 찾아 선택 출고로 이동합니다. 파일별 내용 확인·업무 완료는 상세에서 분리합니다. 기존 기능을 삭제/통합하지 않았습니다.')):
    text(45,y,title,22,True);y=paragraph(body,y-36,18)-35
text(45,y,'추가 검토·미검증',22,True);y-=38
for d in DECISIONS:y=paragraph('• '+d,y,17)-14
c.showPage()

for s in primary:
    number=s['number'];title,change,note=CHANGES[number]
    base(number+' · '+title,('이번 최종 검토 보류' if number=='N04' else '기존 UI 유지' if number in ('N22','N23') else '수정 시안 · 최종 승인 전')+' / 전후 비교')
    paragraph(change,H-160,17)
    text(45,H-207,'수정 전 · UI v0.2',18,True)
    picture(OUT/s['before'],40,H-847,1110,624)
    text(45,H-879,'수정 후 · UI/UX 1차',18,True,'#426fa5')
    picture(OUT/s['after'],40,H-1519,1110,624)
    paragraph(note,126,16)
    c.showPage()
for s in variants:
    base(s['name']+' · '+s['title'],'추가 검토 상태 / '+s['number']+' 관련 / 실제 업무 기능 미연결')
    paragraph(s['change'],H-165,18)
    picture(OUT/s['after'],40,470,1110,900)
    paragraph(s['note'],330,20)
    c.showPage()
c.save();assert page==count
shutil.copyfile(PDF,OUT/PDF.name)

lines=['업무돌이 UI/UX 1차 수정 검토 안내','','1. index.html 더블 클릭 → 수정 후 / 전후 나란히 비교.','2. PDF는 전체 화면 번호와 추가 사례의 검토본입니다.','3. 실제 버튼을 누르려면 원래 작업 폴더의 prototypes/workdori-menu-v03/UI시제품_실행.cmd를 사용합니다.','   Qt 시제품은 기존 프로젝트 Python 환경을 사용합니다. 이 검토 ZIP에는 실행 환경/EXE가 없습니다.','','눌러볼 수 있음: 메뉴·검색·선택·폼 입력·메모리 저장·확인·실패·취소·가상 코멘트 보호.','시연/미연결: 실제 OCR·복사·자동 배차·업무 완료·반복 계산·파일 작업·백업/복원·외부 연동.','모든 입력은 시제품 실행 중에만 유지되며 실제 업무 DB·원문·설정·EXE는 변경되지 않습니다.','','화면별 변경:']
for n,(title,change,note) in CHANGES.items():lines.extend(['',n+' '+title,change,note])
lines+=['','남은 결정/미검증:']+DECISIONS
(OUT/'먼저읽기_수정내역.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
report={'scope':'UI prototype only','shots':len(shots),'assertions':len(result['checks']),'passed':result['passed'],'pdf_pages':count,'product_manifest_unchanged':True,'previous_prototype_unchanged':True,'N22_N23':'exact render equality passed','N04':'deferred','N30_N34':'deferred','database_accessed':False,'real_exe_built':False,'physical_Windows_DPI_verified':False,'pending_decisions':DECISIONS}
(OUT/'review-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
sheet=Image.new('RGB',(1600,((len(shots)+3)//4)*260),'#e8edf5');draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',16)
for i,s in enumerate(shots):
    im=Image.open(OUT/s['after']).convert('RGB');im.thumbnail((390,224));x=i%4*400;y=i//4*260;sheet.paste(im,(x+(400-im.width)//2,y+30));draw.text((x+7,y+6),s['name']+' '+s['title'][:17],font=font,fill='#1b2639')
sheet.save(OUT/'overview.png')
ZIP=OUT/'업무돌이_UIUX_1차수정_검토묶음_2026-11-19.zip'
with zipfile.ZipFile(ZIP,'w',zipfile.ZIP_DEFLATED) as z:
    for f in ('index.html','먼저읽기_수정내역.txt','review-summary.json','overview.png',PDF.name):z.write(OUT/f,f)
    for folder in ('before','after'):
        for f in (OUT/folder).glob('*.png'):z.write(f,f.relative_to(OUT))
with zipfile.ZipFile(ZIP) as z:assert z.testzip() is None
print(json.dumps({**report,'pdf':str(PDF),'zip':str(ZIP)},ensure_ascii=False,indent=2))
