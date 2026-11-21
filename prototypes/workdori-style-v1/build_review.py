"""Create the UI review book/gallery from verified synthetic Qt captures."""
from pathlib import Path
import json,hashlib,sys,shutil,zipfile
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image,ImageDraw,ImageFont
from review_data import CHANGES,DECISIONS,REFERENCES
from design_tokens import TOKENS

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-style-v1-20261119'
CAP=OUT/'screens-reviewed'
PDF_DIR=ROOT/'output/pdf/workdori-style-v1-20261119';PDF_DIR.mkdir(parents=True,exist_ok=True)
PDF=PDF_DIR/'업무돌이_디자인스타일_전후비교_1920x1080_2026-11-19.pdf'
TMP=ROOT/'.local/workdori-style-v1-20261119'
result=json.loads((CAP/'result.json').read_text(encoding='utf-8'));assert result['passed']
sys.path.insert(0,str(ROOT/'scripts'))
from module_manifest import manifest
assert manifest(ROOT)==json.loads((TMP/'baseline.json').read_text(encoding='utf-8')),'Product source changed during UI task'
previous_hash=json.loads((TMP/'previous-prototypes.json').read_text(encoding='utf-8'))
assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==value for p,value in previous_hash.items()),'Previous prototype changed'
old_dir=ROOT/'output/design/workdori-uiux-round1-20261119/screens-final'
old=json.loads((old_dir/'result.json').read_text(encoding='utf-8'))['shots']
old_by_name={s['name']:s for s in old};old_by_number={}
for s in old:old_by_number.setdefault(s['number'],s)
(OUT/'before').mkdir(exist_ok=True);(OUT/'after').mkdir(exist_ok=True)
shots=[]
for s in result['shots']:
    shutil.copyfile(CAP/s['file'],OUT/'after'/s['file'])
    before=old_by_name.get(s['name'],old_by_number[s['number']]);shutil.copyfile(old_dir/before['file'],OUT/'before'/s['file'])
    title,change,note=CHANGES[s['number']]
    shots.append({**s,'after':'after/'+s['file'],'before':'before/'+s['file'],'change':change,'note':note})
primary=[]
for number in CHANGES:primary.append(next(s for s in shots if s['number']==number))
variants=[s for s in shots if s not in primary]

payload=json.dumps(shots,ensure_ascii=False).replace('<','\\u003c')
html='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>업무돌이 디자인 스타일 검토 비교</title>
<style>*{box-sizing:border-box}body{margin:0;background:#171b23;color:#f1f3f8;font:15px 'Malgun Gothic',sans-serif}header{padding:17px 24px;background:#222733;border-bottom:1px solid #414d60}h1{font-size:23px;margin:0 0 8px}small{color:#b2bdcf}main{display:flex;height:calc(100vh - 100px)}nav{width:300px;flex-shrink:0;overflow:auto;background:#222733;padding:10px}nav button{display:block;text-align:left;width:100%;background:none;border:1px solid transparent;color:#f1f3f8;font:inherit;padding:11px;border-radius:5px;margin:3px 0;cursor:pointer}nav button[aria-current=true]{background:#283f64;border-color:#699bf7}section{flex:1;min-width:0;overflow:auto;padding:22px}.tools{display:flex;gap:9px;margin-bottom:15px}select,button{font:inherit}.tools button,select{padding:8px;background:#303846;color:#f1f3f8;border:1px solid #526079;border-radius:5px}h2{margin:7px 0;font-size:23px}p{line-height:1.7;margin:6px 0}.note{color:#b2bdcf}.badge{display:inline-block;background:#283f64;border:1px solid #699bf7;border-radius:4px;padding:4px 9px}.views{display:flex;gap:16px;align-items:flex-start}.pane{min-width:0;flex:1}.pane img{display:block;width:100%;height:auto;background:#11151d;border:1px solid #414d60}.pane strong{display:block;padding:10px 0}.actual{overflow:auto}.actual img{width:auto;max-width:none}.hide{display:none}a{color:#8db6ff}.banner{padding:10px 12px;background:#222a36;border-left:3px solid #699bf7;margin:12px 0}@media(max-width:900px){nav{width:210px}.views{display:block}.pane{margin-bottom:15px}section{padding:12px}}</style>
<header><h1>업무돌이 · 디자인 스타일 검토</h1><small>1920 × 1080 · 합성 시제품 · N01~N29 · N04 보류 / N22·N23 유지 / 라이트 보류</small></header>
<main><nav id="list"></nav><section><div class="tools"><select id="mode"><option value="after">수정 후</option><option value="compare">전후 나란히</option></select><button id="zoom">원본 크기</button><a href="PDF_NAME">PDF 검토본</a></div><span class="badge" id="status"></span><h2 id="title"></h2><p id="change"></p><p id="note" class="note"></p><div class="banner">이 페이지는 화면 이미지 비교용입니다. 실제 버튼 조작은 별도 Qt 시제품에서 합니다. 업무 DB·설정·EXE는 변경하지 않았습니다.</div><div class="views"><div class="pane hide" id="beforePane"><strong>수정 전 · UI/UX 1차</strong><img id="before" alt="수정 전"></div><div class="pane" id="afterPane"><strong>수정 후 · UI 검토 제안</strong><img id="after" alt="수정 후"></div></div></section></main>
<script>const data=PAYLOAD;const $=id=>document.getElementById(id);let selected=0;function select(i){selected=i;const s=data[i];$('title').textContent=s.name+' · '+s.title;$('change').textContent=s.change;$('note').textContent=s.note;$('before').src=s.before;$('after').src=s.after;$('status').textContent=s.scope==='deferred'?'이번 최종 검토 보류':s.scope==='preserved'?'기존 UI 유지':s.scope==='proposal'?'역할·배치 검토 제안':'수정 시안 · 최종 승인 전';document.querySelectorAll('nav button').forEach((b,j)=>b.setAttribute('aria-current',String(i===j)))}data.forEach((s,i)=>{const b=document.createElement('button');b.textContent=s.name+' '+s.title;b.onclick=()=>select(i);$('list').append(b)});$('mode').onchange=()=>{$('beforePane').classList.toggle('hide',$('mode').value!=='compare')};$('zoom').onclick=()=>{const a=$('afterPane').classList.toggle('actual');$('beforePane').classList.toggle('actual',a);$('zoom').textContent=a?'폭에 맞춤':'원본 크기'};select(0);</script></html>'''.replace('PAYLOAD',payload).replace('PDF_NAME',PDF.name)
(OUT/'index.html').write_text(html,encoding='utf-8')

pdfmetrics.registerFont(TTFont('K','C:/Windows/Fonts/malgun.ttf'));pdfmetrics.registerFont(TTFont('KB','C:/Windows/Fonts/malgunbd.ttf'))
W,H=1190,1700;count=5+len(primary)+len(variants);c=canvas.Canvas(str(PDF),pagesize=(W,H),pageCompression=1)
c.setTitle('업무돌이 디자인 스타일 검토 - 전후 비교');c.setAuthor('업무돌이 UI 검토')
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
    text(45,H-45,'WORKDORI / DESIGN STYLE REVIEW',14,True,'#426fa5')
    text(45,H-89,title,27,True);text(45,H-123,sub,15)
    c.setStrokeColorRGB(.78,.82,.88);c.line(45,58,W-45,58)
    text(45,30,'2026.11.19 · 제품 코드 / DB / 원문 / 설정 / 정식 EXE 변경 없음',12)
    text(W-130,30,f'{page:02d} / {count:02d}',12)
def picture(path,x,y,width,height):
    im=Image.open(path);iw,ih=im.size;scale=min(width/iw,height/ih)
    if iw<1000:scale=min(scale,1.4)
    sw,sh=iw*scale,ih*scale;c.drawImage(str(path),x+(width-sw)/2,y+(height-sh)/2,width=sw,height=sh)


base('업무돌이 · 공통 디자인 스타일 검토','기준: UI/UX 1차 수정 시제품 / 기능 개발 없이 시각 체계만 개선')
y=H-195
for line in ('차분한 차콜, 필요한 곳에만 쓰는 블루, 읽기 쉬운 목록과 입력창.',
             'Linear의 시각 위계 · Odoo의 정보 그룹 · Notion의 읽기 구조 · shadcn/ui의 요소 일관성을 참고했습니다.',
             '외부 UI 코드나 라이브러리를 도입하지 않고 기존 PySide6에서 자체 스타일로 해석했습니다.'):
    y=paragraph(line,y,21)-18
picture(OUT/'after/N01.png',45,540,1100,650)
y=430
for line in (f"합성 UI 검사 {len(result['checks'])}개 통과(캡처 포함), 화면 {len(shots)}개.",
             'N22·N23 내부 구조·좌표·글꼴·값과 원본/검수 패널 내부 렌더링은 이전과 같습니다.',
             'N04·라이트는 보류, N24·N25 역할과 N15 실제 기록 방식은 미확정입니다.',
             '제품 코드·업무 DB·원문·설정·기존 EXE와 이전 시제품은 변경하지 않았습니다.'):
    y=paragraph(line,y,18)-18
c.showPage()

items=list(CHANGES.items())
for part,(start,end) in enumerate(((0,15),(15,29)),1):
    base(f'화면별 디자인 적용 {part} / 2')
    y=H-175
    for number,(title,change,note) in items[start:end]:
        text(45,y,number,18,True,'#426fa5');text(120,y,title,19,True)
        y=paragraph(change,y-29,16,width=1010,x=120)-27
    c.showPage()

base('공통 디자인 기준과 참고 자료')
y=H-185
text(45,y,'색상과 위계',24,True);y-=58
for i,(key,name) in enumerate((('canvas','배경'),('sidebar','메뉴'),('surface','정보 표면'),('input','입력'),('blue','강조'),('selected','선택'))):
    x=45+i*185;c.setFillColor(TOKENS[key]);c.roundRect(x,y-100,165,90,7,fill=1,stroke=0);text(x,y-126,name,16,True);text(x,y-151,TOKENS[key],15)
y-=215
for line in ('본문·입력·표 16px / 보조·표 머리글 14px / 구역 제목 18px / 화면 제목 28px / 큰 거래처명 36px.',
             '숫자 열은 머리글과 값 모두 오른쪽 정렬. 글리프 폭을 확인했고 긴 문구의 원문은 툴팁으로 제공합니다.',
             '선택은 블루 경계, 호버는 배경 변화. 증빙 노랑·완료 회색·AJ 주황 의미를 선택으로 덮지 않습니다.',
             '주요 버튼만 블루, 취소/닫기는 중립, 삭제·복원 확인은 주의 색입니다.'):
    y=paragraph(line,y,18)-16
text(45,y,'대비 계산과 실제 표시 확인',22,True);y-=42
for name,ratio in result['contrast_ratios'].items():
    text(45,y,f'{name:12}  {ratio:.2f} : 1',17);y-=29
y-=25;y=paragraph('8개 조합 4.5:1 이상. 주요 4개 색 토큰의 PNG 표시도 확인했습니다. 전체 접근성 인증이나 물리 모니터 검증을 뜻하지 않습니다.',y,16)-28
text(45,y,'공식 참고 자료 · 자체 해석',22,True);y-=42
for title,url,note in REFERENCES:
    text(45,y,title,17,True,'#426fa5');c.linkURL(url,(45,y-5,1100,y+21),relative=0,thickness=0);y=paragraph(note,y-28,15)-20
c.showPage()

base('보존 범위 · 적용하지 않은 요소 · 남은 결정')
y=H-190
for title,body in (
('동작은 기존 시제품 재사용','명칭·기본 체크·입력·미저장 두 버튼과 ×·구체적 실패 안내·AJ 저장 확인·KPP 구분·2영역 마감·달력 2:1·코멘트 보호·빈 상태 문구를 유지합니다. 저장은 실행 메모리 전용입니다.'),
('OCR 보호','새 스타일의 상속을 분리했습니다. 외곽 공통 메뉴/배경은 바뀌지만 내부 원본·후보·검수 구성은 유지합니다. 새로운 OCR 엔진이나 업무 기능은 연결하지 않았습니다.'),
('Qt 환경의 대안','웹 전용 글꼴·backdrop blur·복잡한 애니메이션은 가져오지 않았습니다. 기존 Windows 글꼴, 얇은 경계·차분한 표면·즉시 호버/포커스·Qt 대화상자를 사용합니다.'),
('참고 자료의 확인 한계','공식 설명과 사용자 지정 원칙을 참고했습니다. 일부 이미지 CDN과 Odoo 본문은 접근/시간 초과가 있어 전체 앱을 직접 비교하지 못했습니다. 특정 앱의 픽셀 복제나 로그인 검증을 주장하지 않습니다.'),
('검증 범위','Qt offscreen 합성 검사입니다. 실제 업무 저장·OCR·배차·증빙·반복 계산·백업/복원, Windows 물리 DPI/IME 및 다른 PC는 미검증입니다. 새 기능·저장 형식·정식 EXE는 만들지 않았습니다.')):
    text(45,y,title,22,True);y=paragraph(body,y-38,18)-34
text(45,y,'추가 결정',22,True);y-=40
for line in DECISIONS:y=paragraph('• '+line,y,17)-15
c.showPage()

for s in primary:
    number=s['number'];title,change,note=CHANGES[number]
    base(number+' · '+title,('이번 최종 검토 보류' if number=='N04' else '기존 UI 유지' if number in ('N22','N23') else '수정 시안 · 최종 승인 전')+' / 전후 비교')
    paragraph(change,H-160,17)
    text(45,H-207,'수정 전 · UI/UX 1차',18,True)
    picture(OUT/s['before'],40,H-847,1110,624)
    text(45,H-879,'수정 후 · 공통 디자인 스타일',18,True,'#426fa5')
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

lines=['업무돌이 디자인 스타일 검토 안내','','1. index.html 더블 클릭 → 수정 후 / 전후 나란히 비교.','2. PDF는 전체 화면 번호와 추가 사례의 검토본입니다.','3. 실제 버튼을 누르려면 원래 작업 폴더의 prototypes/workdori-style-v1/UI시제품_실행.cmd를 사용합니다.','   Qt 시제품은 기존 프로젝트 Python 환경을 사용합니다. 이 검토 ZIP에는 실행 환경/EXE가 없습니다.','','눌러볼 수 있음: 메뉴·검색·선택·폼 입력·메모리 저장·확인·실패·취소·가상 코멘트 보호.','시연/미연결: 실제 OCR·복사·자동 배차·업무 완료·반복 계산·파일 작업·백업/복원·외부 연동.','모든 입력은 시제품 실행 중에만 유지되며 실제 업무 DB·원문·설정·EXE는 변경되지 않습니다.','','화면별 변경:']
for n,(title,change,note) in CHANGES.items():lines.extend(['',n+' '+title,change,note])
lines+=['','남은 결정/미검증:']+DECISIONS
lines+=['','공식 참고 자료:']+[title+'\n'+url+'\n'+note for title,url,note in REFERENCES]
(OUT/'먼저읽기_수정내역.txt').write_text('\n'.join(lines),encoding='utf-8-sig')
report={'scope':'UI prototype style only','shots':len(shots),'assertions':len(result['checks']),'passed':result['passed'],'pdf_pages':count,'contrast_ratios':result['contrast_ratios'],'product_manifest_unchanged':True,'previous_prototype_unchanged':True,'N22_N23':'widget structure/geometry/fonts/values and panel interiors preserved; shared shell restyled','N04':'deferred','N30_N34':'deferred','database_accessed':False,'real_exe_built':False,'physical_Windows_DPI_verified':False,'pending_decisions':DECISIONS,'references':REFERENCES}
(OUT/'review-summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
sheet=Image.new('RGB',(1600,((len(shots)+3)//4)*260),'#e8edf5');draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',16)
for i,s in enumerate(shots):
    im=Image.open(OUT/s['after']).convert('RGB');im.thumbnail((390,224));x=i%4*400;y=i//4*260;sheet.paste(im,(x+(400-im.width)//2,y+30));draw.text((x+7,y+6),s['name']+' '+s['title'][:17],font=font,fill='#1b2639')
sheet.save(OUT/'overview.png')
ZIP=OUT/'업무돌이_디자인스타일_검토묶음_2026-11-19.zip'
with zipfile.ZipFile(ZIP,'w',zipfile.ZIP_DEFLATED) as z:
    for f in ('index.html','먼저읽기_수정내역.txt','review-summary.json','overview.png',PDF.name):z.write(OUT/f,f)
    for folder in ('before','after'):
        for f in (OUT/folder).glob('*.png'):z.write(f,f.relative_to(OUT))
with zipfile.ZipFile(ZIP) as z:assert z.testzip() is None
print(json.dumps({**report,'pdf':str(PDF),'zip':str(ZIP)},ensure_ascii=False,indent=2))
