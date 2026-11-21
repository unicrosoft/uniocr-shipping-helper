from pathlib import Path
import json,shutil,subprocess
from PIL import Image,ImageDraw,ImageFont
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
import pdfplumber
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'output/design/workdori-date-center-v13-20261119';CAP=OUT/'native'
DEST=ROOT/'output/pdf/workdori-date-center-v13-20261119';DEST.mkdir(parents=True,exist_ok=True)
FONT=ROOT/'prototypes/workdori-readable-light-v12/assets/fonts'
for name,file in [('P','Pretendard-Regular.ttf'),('B','Pretendard-Bold.ttf')]:pdfmetrics.registerFont(TTFont(name,str(FONT/file)))
pdf=DEST/'업무돌이_날짜입력_수직중앙정렬_v1.3_2026-11-19.pdf'
c=canvas.Canvas(str(pdf),pagesize=(1920,1080));c.setTitle('업무돌이 날짜 입력 수직 중앙 정렬 검토')
BG='#F8FAFC';TEXT='#182230';SUB='#475467';BLUE='#155EEF'
def text(x,y,t,size=24,font='P',color=TEXT):c.setFillColor(color);c.setFont(font,size);c.drawString(x,1080-y-size,t)
def image(file,x,y,w,h):c.drawImage(ImageReader(str(file)),x,1080-y-h,w,h,mask='auto')
def start(title,sub):
 c.setFillColor(BG);c.rect(0,0,1920,1080,fill=1,stroke=0);text(48,32,title,36,'B');text(48,86,sub,22,color=SUB)
def end(n):text(48,1038,'UI 시제품 전용 · 합성 자료 · 제품/DB/설정/EXE 변경 없음',18,color=SUB);text(1780,1038,f'{n} / 4',18,color=SUB);c.showPage()
start('날짜 입력창 수직 중앙 정렬','1920×1080 · Windows 100% · Pretendard와 기존 입력창 크기 유지')
text(64,152,'변경 전',28,'B');text(1000,152,'변경 후',28,'B',BLUE)
image(CAP/'N11-1-before.png',64,216,684,176);image(CAP/'N11-1-after.png',1000,216,684,176)
text(64,416,'동일한 2026.11.30 입력창 · 4배 확대 · 기준선은 화면에 표시하지 않음',22,color=SUB)
lines=[('원인','바깥 입력창은 44px인데 내부 편집기에 48px 최소 높이가 남아 아래로 넘쳤습니다.'),('수정','날짜 전용 내부 높이 제약을 해제하고 Qt가 계산한 중앙 영역에 다시 배치했습니다.'),('유지','외부 크기와 가로 위치, 날짜 값·형식, Pretendard를 그대로 유지했습니다.'),('화살표','오른쪽 중앙 정렬을 명시하고 기존 가로 위치를 보존했습니다.')]
for i,(label,body) in enumerate(lines):text(64,512+i*104,label,25,'B');text(232,512+i*104,body,24)
end(1)
# Full native screenshots remain exactly 1920x1080 on these pages.
image(CAP/'N11-after.png',0,0,1920,1080);c.showPage()
image(CAP/'N02-after.png',0,0,1920,1080);c.showPage()
start('공통 컴포넌트 적용 및 검증','같은 날짜 입력창을 사용하는 화면에 공통 규칙 적용 · 기존 정상 정렬은 유지')
items=[('N02 일별 출고','N02-0-after.png'),('N08 AJ 전표','N08-0-after.png'),('N10 KPP 관리','N10-0-after.png'),('N11 마감·정산','N11-1-after.png'),('N12 월력','N12-0-after.png'),('N13 주력','N13-0-after.png'),('N14 일력','N14-0-after.png'),('N15 업무일지','N15-0-after.png')]
for i,(label,file) in enumerate(items):
 x=64+(i%4)*464;y=164+(i//4)*180;text(x,y,label,23,'B');im=Image.open(CAP/file);w,h=im.size;image(CAP/file,x,y+48,w*1.7,h*1.7)
r=json.loads((OUT/'native-result.json').read_text(encoding='utf-8'));s=json.loads((OUT/'scope-result.json').read_text(encoding='utf-8'))
text(64,560,f"Windows 100%: 날짜창 13개 / 검사 {r['passed']}개 통과, 실패 {r['failed']}개",27,'B')
text(64,610,'키보드 수정 · 달력 선택 · 월/일 날짜 독립 · 포커스/읽기 전용/비활성 상태 확인',23)
text(64,662,'Qt 텍스트 영역은 입력창 중심과 일치. 실제 숫자·화살표는 래스터 반올림 범위 1px 이내.',23)
text(64,722,f"비대상 18개 화면 픽셀 동일 및 보존 검사: {s['passed']}개 통과, 실패 {s['failed']}개",25,'B')
text(64,778,'이전 시제품 120개 파일과 제품 파일 해시 동일. SQLite 및 네트워크 접근 차단.',23)
text(64,846,'검사기 보완: 상태별 기존 크기 비교, 인접 월의 동일 숫자와 구분해 날짜 선택.',22,color=SUB)
text(64,904,'미검증: 125%·150%·200%, 다른 PC, 정식 EXE, 실제 업무 자료 및 장시간 사용.',22,color=SUB)
end(4);c.save()
# Single compact comparison image for inline review.
im=Image.new('RGB',(1440,480),'#F8FAFC');d=ImageDraw.Draw(im)
f=ImageFont.truetype(str(FONT/'Pretendard-Bold.ttf'),30);small=ImageFont.truetype(str(FONT/'Pretendard-Regular.ttf'),24)
d.text((40,26),'날짜 입력창 · 변경 전 / 변경 후',font=f,fill=TEXT)
for x,state,label in [(40,'before','변경 전'),(760,'after','변경 후')]:
 d.text((x,106),label,font=f,fill=TEXT if state=='before' else BLUE)
 crop=Image.open(CAP/f'N11-1-{state}.png').convert('RGB');crop=crop.resize((crop.width*3,crop.height*3),Image.Resampling.NEAREST);im.paste(crop,(x,172))
d.text((40,374),'입력창 크기·가로 위치·Pretendard 유지 / 임의의 글자 이동 없이 중앙 정렬',font=small,fill=SUB)
im.save(OUT/'comparison.png')
render=DEST/'rendered';render.mkdir(exist_ok=True)
subprocess.run([shutil.which('pdftoppm'),'-r','72','-png',str(pdf),str(render/'page')],check=True)
with pdfplumber.open(pdf) as p:
 assert len(p.pages)==4
 assert all(page.width==1920 and page.height==1080 for page in p.pages)
 for page in p.pages:
  assert all(ch['x0']>=0 and ch['x1']<=1920 and ch['top']>=0 and ch['bottom']<=1080 for ch in page.chars)
contact=Image.new('RGB',(1280,720),'white')
for i,path in enumerate(sorted(render.glob('page-*.png'))):
 page=Image.open(path);page.thumbnail((640,360));contact.paste(page,((i%2)*640,(i//2)*360))
contact.save(DEST/'contact.png');print(pdf)
