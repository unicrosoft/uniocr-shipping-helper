"""PDF from synthetic Qt captures only. Use the existing bundled PDF runtime."""
from pathlib import Path
from PIL import Image,ImageOps,ImageDraw
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from pypdf import PdfReader
import pypdfium2 as pdfium
import json

ROOT=Path(__file__).resolve().parents[2];CAP=ROOT/'output/pallet-step4-v1';OUT=ROOT/'output/pdf';OUT.mkdir(exist_ok=True,parents=True)
PDF=OUT/'업무돌이_AJ전표_KPP관리_UI_저장설계_2026-11-22.pdf'
for key,weight in [('P','Regular'),('S','SemiBold'),('B','Bold')]:pdfmetrics.registerFont(TTFont(key,str(CAP/f'Pretendard-{weight}.ttf')))
W,H=1920,1080;C=canvas.Canvas(str(PDF),pagesize=(W,H));C.setTitle('업무돌이 AJ 전표·KPP 관리 UI 및 DB11 저장 제안');C.setAuthor('Workdori design review')
PAGE=0


def p(text,x,y,width,size=27,font='P',color='#182230'):
    para=Paragraph(text,ParagraphStyle('p',fontName=font,fontSize=size,leading=size*1.4,textColor=HexColor(color),wordWrap='CJK'))
    _,height=para.wrap(width,H);assert y-height>=45,(PAGE,text,'bottom overflow')
    para.drawOn(C,x,y-height);return y-height


def page(title,subtitle='설계 검토본 · 합성 자료만 사용 · 실제 제품/DB/설정/EXE 변경 없음'):
    global PAGE
    PAGE+=1;C.setFillColor(HexColor('#F8FAFC'));C.rect(0,0,W,H,fill=1,stroke=0)
    p(title,48,1038,1824,37,'B');p(subtitle,48,977,1824,21,color='#475467')
    C.setStrokeColor(HexColor('#CBD5E1'));C.line(48,925,1872,925)


def end():
    C.setFillColor(HexColor('#475467'));C.setFont('P',17);C.drawString(48,24,'업무돌이 단계4 · 2026.11.22 · DB11은 미적용 제안');C.drawRightString(1872,24,str(PAGE));C.showPage()


def box(x,top,width,height,title,text,accent=False):
    C.setFillColor(HexColor('#E8F0FF' if accent else '#FFFFFF'));C.setStrokeColor(HexColor('#155EEF' if accent else '#CBD5E1'))
    C.roundRect(x,top-height,width,height,10,fill=1,stroke=1)
    y=p(title,x+24,top-24,width-48,29,'S')-22
    bottom=p(text,x+24,y,width-48,26)
    assert bottom>=top-height+18,(PAGE,title,'card overflow')


def draw(name,x,y,width,height):
    image=Image.open(CAP/name);scale=min(width/image.width,height/image.height);w=image.width*scale;h=image.height*scale
    C.drawImage(str(CAP/name),x+(width-w)/2,y+(height-h)/2,w,h)


def screen(title,name,subtitle):
    page(title,subtitle);draw(name,48,65,1824,842);end()


page('AJ 전표 · KPP 관리 — UI와 실제 저장 설계')
p('문서는 문서대로, 실제 이동과 잔량은 따로',64,882,1780,45,'B')
p('기존 AJ16개 항목·KPP4탭을 살리고, 기초·출고·회수·조정의 근거와 수량을 구분합니다.',64,798,1780,29)
box(64,690,560,375,'KPP 잔량','우리 업체 → 거래처 → 장소<br/>→ 종류·규격별 계정<br/><br/>확인된 소계와 미등록을 구분<br/>선택 날짜 종료 시점의 잔량',True)
box(672,690,560,375,'AJ 문서·실제 확인','원문 기재 / OCR 후보<br/>사용자 검수 / 실제 이동<br/><br/>각각 별도 확인<br/>기존 증빙·전표 마감 유지',True)
box(1280,690,576,375,'저장·복원 제안','같은 출고 DB에 부속 구조<br/>DB10 → 11은 별도 승인 필요<br/><br/>전환 전 전체/DB 백업<br/>옛 백업 복원 시 현재 원장 보존',True)
p('이번에 확정된 정책: 계정 범위 분리 · 음수 저장 차단 · 일자별 마감 잔량 · 옛 DB10 복원 시 현재 AJ/KPP 보존·연결 재확인',64,245,1780,26,'S')
p('시제품 저장은 메모리입니다. DB 전환·원본 파일 첨부·실제 OCR·영구 저장·실제 마감은 연결하지 않았습니다.',64,137,1780,25,color='#9A5700');end()

page('01  기존 구조 유지 · 정보의 의미를 분명하게')
p('변경 전: 고정 합성 잔량',64,885,840,27,'S');p('변경 후: 기록별 열과 미등록 구분',992,885,864,27,'S')
draw('kpp-before.png',64,320,864,510);draw('kpp-overview.png',992,320,864,510)
box(64,280,1792,190,'유지한 것 / 바꾼 것','왼쪽 요약·오른쪽4탭, 고가시성 라이트·선택600·블루 테두리를 유지했습니다.<br/>기초/출고/회수/조정/마감 잔량을 나누고 조회 범위와 미등록 장소를 명시했습니다. 두 화면은 모두 합성 예시이며 실데이터 변환이 아닙니다.')
end()

screen('02  KPP — 장소별 잔량과 거래처 소계','kpp-overview.png','같은 업체·종류·규격: 사천12장 + 청주18장 = 확인된30장 / 기초 미등록1곳은 전체 확정 수량에 포함하지 않음')

page('03  KPP — 출고/회수/조정 입력과 영향 확인')
draw('movement-out.png',48,67,1280,842)
box(1352,900,520,310,'현재 기록만 반영','실제 확인 수량을 직접 입력<br/>저장 전 장소/전후 잔량 확인<br/>확인창을 거쳐 명시적 저장',True)
box(1352,566,520,410,'서로 다른 조작','출고 후보 연결 ≠ 수량 확정<br/>기록 저장 ≠ 배송 완료<br/>AJ 검수 ≠ KPP 입출고<br/><br/>미저장 입력·메모·연결 보호<br/>저장 실패 시 기존 기록 유지')
end()

page('04  음수 저장 차단 — 입력은 그대로 보호')
draw('movement-blocked.png',48,67,1280,842)
box(1352,900,520,310,'오늘의 잔량 확인','현재12장 − 회수20장<br/>= −8장<br/><br/>사유를 표시하고 저장 비활성',True)
box(1352,566,520,410,'소급 기록도 검사','11/10 회수12장 입력은<br/>오늘 잔량이0이어도<br/>11/10 잔량 −2장 때문에 차단<br/><br/>저장 계층에서도 같은 검증<br/>다른 장소의 잔량을 빌려 쓰지 않음')
end()

page('05  기초 미등록과 명시적0은 다릅니다')
draw('opening-zero.png',48,67,1280,842)
box(1352,900,520,310,'미등록','기초를 알 수 없는 상태<br/>0으로 추측하지 않음<br/>확인된 거래처 소계에서 제외<br/>실제 이동 입력 전 기초 확인')
box(1352,566,520,410,'사용자가 확인한0','기준일과0장을 직접 등록<br/>정상적인 기초 값으로 계산<br/><br/>기초는 중복으로 더하지 않음<br/>잘못된 기초는 정정 이력 보존<br/>이후 날짜 음수 여부까지 검사',True)
end()

screen('06  AJ — 원문·후보·검수·실제 수량 분리','aj-review.png','기재12판 / OCR후보10판 / 사용자 검수12판 / 실제 이동 미확인 · 주황 수량 수정과 블루 선택 테두리 공존')

page('07  AJ — 기존16개 입력 항목·스크롤·저장 확인 유지')
draw('aj-form.png',48,67,1150,842)
box(1240,900,632,350,'기존 입력 구조 재사용','전표 기본 / 발송처·도착처<br/>운송 정보 / 품목·비고<br/><br/>본문은 스크롤, 저장/취소 고정<br/>미정 날짜·기사·연락처를 만들지 않음',True)
box(1240,526,632,370,'구현 전 검토할 기준','옛 시안의 비고 외15개 필수를<br/>실제 업무 필수조건으로 자동 채택하지 않음<br/><br/>전표 내용 저장·수량 검수·실제 확인은 별도<br/>기존 증빙 확인과 마감 규칙은 유지')
end()

page('08  기존 출고·증빙 연결은 현재 기록에만')
draw('proof-link.png',48,215,1160,680)
box(1240,900,632,340,'직접 선택 → 편집에 연결','원래 출고의 업체/장소와 비교<br/>준비12판을 실제12판으로 채우지 않음<br/>선택 취소 시 입력 그대로<br/>마지막 기록 저장은 별도',True)
box(1240,536,632,360,'원본 보존 설계','출고 증빙의 bytes/해시를 확인하고<br/>AJ 소유 사본 보관을 명시적으로 확인<br/>원래 출고 원본/검수/마감은 바꾸지 않음<br/><br/>옛 백업에서 proof가 없어도 AJ원본 보존')
p('한 출고의 분할 회수·독립 회수도 고려합니다. 연결 건수를 실제 이동 수량으로 계산하거나 다른 출고에 전파하지 않습니다.',64,145,1780,26)
end()

page('09  미저장 보호와 저장 경계를 유지합니다')
draw('unsaved.png',80,497,980,330)
box(1110,900,762,380,'입력 보호','수량·메모·선택한 연결을 dirty 상태에 포함<br/>취소·×·Esc에서 계속 편집 또는 변경 버리기<br/>저장 실패 시 입력을 남기고 성공으로 표시 안 함',True)
box(64,435,996,300,'각 절차는 사용자가 직접','문서 내용 저장 → 기재 수량 검수 → 실제 이동 확인<br/>KPP 기록 저장 → 기존 증빙/전표 마감은 별도<br/><br/>저장 후 다른 출고나 다음 문서로 자동 이동하지 않습니다.')
box(1110,496,762,361,'원장 정정 제안','기존 기록을 덮어쓰지 않고 revision 추가<br/>작성 시각·효력일·사유·전후 값 유지<br/>현재 head만 새 버전으로 연결<br/>정정/취소도 이후 일자 음수 검사')
end()

page('10  실제 저장 제안 — 같은 출고 SQLite의 DB11 부속 구조')
box(64,900,560,340,'기존 자료 · 변경하지 않음','출고 / Item / 계산 스냅샷<br/>업체·거래처·납품 장소<br/>원문·proof·기존 완료 이력<br/><br/>계정/연결 후보로만 참조')
box(672,900,560,340,'KPP 계정과 기록','pallet_accounts<br/>업체·거래처·장소·종류·규격<br/>pallet_entries + revisions<br/>기초/out/return/adjust<br/>일자별 마감 검증',True)
box(1280,900,576,340,'AJ 문서와 원본','pallet_aj_documents + revisions<br/>기재/검수/실제 확인 분리<br/>pallet_files 원본 BLOB/해시<br/>pallet_source_links 당시 근거<br/>pallet_events 변경 이력',True)
box(64,536,868,360,'원자 저장과 충돌 보호','원장·원본·연결·이력을 하나의 쓰기 트랜잭션으로<br/>최신 revision/중복 operation/계정/해시 재검증<br/>소급 변경은 해당 계정의 이후 모든 날짜 확인<br/>부분 성공 없음 · 실패 시 기존 자료 rollback')
box(964,536,892,360,'조용한 형식 확장 대신 명시적 승인','DB10에는 실제 원장·AJ독립 원본의 저장 계약이 없음<br/>Item/memo/proof에 새 의미를 몰래 넣지 않음<br/>DB10 → 11은 이번 검토 후 별도 승인<br/>업무일지1 · 달력2 · ZIP1 유지 제안')
end()

page('11  백업·복원 — 기록과 원본의 무손실 보존')
box(64,900,868,340,'전환 전','사용자의 DB11 전환 승인<br/>→ 전체3모듈/설정 보관과 무결성 확인<br/>→ 별도 DB10 SQLite 백업<br/>→ 단일 트랜잭션 확장 · 새 표는 빈 상태',True)
box(964,900,892,340,'새 DB11 백업 복원','백업 당시의 원장/원본/revision/연결 복원<br/>현재 자료는 복원 전 전체 보관본에 유지<br/>현재 가격·장소로 과거 수량을 다시 계산하지 않음<br/>실패/중단은 전체 되돌리기')
box(64,536,868,360,'옛 DB10 이하 백업 복원','사용자 선택: 현재 AJ/KPP·원본·이력 보존<br/>준비 파일에서 출고·장소 연결만 검증<br/>맞지 않는 연결은 확인 필요 · 기록 수량은 유지<br/>새 업체 생성·이름 자동 연결·자동 재출고 없음',True)
box(964,536,892,360,'기존 정책·호환성','원본 archive 미변경 · 실제 대상 교체 전 검사<br/>기존DB10/9/8/7 복원 정책도 그대로 유지<br/>옛EXE는 DB11을 거부<br/>구버전 복귀에는 전환 전 보관본 필요')
end()

page('12  검증 결과와 승인 전 남은 항목')
box(64,900,868,350,'이번에 확인한 것','독립 시제품22개: offscreen/Windows 각각 통과<br/>범위별 소계·미등록/0·음수/소급·기초 정정<br/>원문/검수/실제 분리·미저장·실패 입력 유지<br/>Qt100% 합성 화면 캡처 · 제품/기존시안 지문 보존',True)
box(964,900,892,350,'이번에 하지 않은 것','실제 DB/원문 접근 · SQLite/영구 저장/복원<br/>실제 OCR·파일 첨부·기존 완료 상태 변경<br/>제품 코드 수정 · EXE 빌드<br/>200%/다른PC/클린PC 검증')
box(64,526,868,370,'구현 전 승인 대상','DB11 부속 표/전환·원본 사본 소유 구조<br/>AJ 실제 필수 항목·정정/취소 사유<br/>사용 중지된 거래처/장소의 회수 입력 조건<br/>원문/검수/실제 수량 차이 확인 절차')
box(964,526,892,370,'구현 단계의 완료 기준','합성 DB11 저장·정정·취소·재실행<br/>신구 백업 원본 포함 복원·실패/중단 되돌리기<br/>출고/증빙/마감·DB10 당시 값의 회귀 확인<br/>관련 모듈 검사 후 실제 EXE 확인')
end();C.save()
reader=PdfReader(PDF);assert len(reader.pages)==PAGE
for page in reader.pages:assert page.extract_text().strip()
render=OUT/'pallet-step4-rendered';render.mkdir(exist_ok=True)
document=pdfium.PdfDocument(PDF)
tiles=[]
for i in range(len(document)):
    page=document[i];bitmap=page.render(scale=.55);img=bitmap.to_pil();img.save(render/f'page-{i+1:02d}.png')
    thumb=ImageOps.contain(img,(480,270));tile=Image.new('RGB',(500,310),'#F1F5F9');tile.paste(thumb,((500-thumb.width)//2,8));ImageDraw.Draw(tile).text((12,286),str(i+1),fill='#182230');tiles.append(tile)
    bitmap.close();page.close()
document.close();sheet=Image.new('RGB',(1500,((len(tiles)+2)//3)*310),'white')
for i,tile in enumerate(tiles):sheet.paste(tile,((i%3)*500,(i//3)*310))
sheet.save(render/'contact-sheet.png')
(CAP/'pdf-check.json').write_text(json.dumps(dict(file=str(PDF.relative_to(ROOT)),pages=PAGE,all_pages_text_present=True,rendered_pages=PAGE,renderer='existing pypdfium2; Poppler not found in available tools'),ensure_ascii=False,indent=2),encoding='utf-8')
print(str(PDF));print('pages',PAGE)
