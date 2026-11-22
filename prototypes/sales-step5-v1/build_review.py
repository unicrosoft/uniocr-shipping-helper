"""Review PDF from synthetic UI captures; no product imports or data access."""
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from PIL import Image
from pypdf import PdfReader

ROOT=Path(__file__).resolve().parents[2];CAP=ROOT/'output/sales-step5-v1';OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
PDF=OUT/'업무돌이_판매실적_판매일보_UI_저장설계_2026-11-22.pdf'
for key,weight in [('P','Regular'),('S','SemiBold'),('B','Bold')]:pdfmetrics.registerFont(TTFont(key,str(CAP/f'Pretendard-{weight}.ttf')))
W,H=1920,1200;C=canvas.Canvas(str(PDF),pagesize=(W,H));C.setTitle('업무돌이 판매 실적·판매일보 UI 및 저장 설계');C.setAuthor('Workdori UI review');PAGE=0


def p(text,x,y,width,size=28,font='P',color='#182230'):
    para=Paragraph(text,ParagraphStyle('p',fontName=font,fontSize=size,leading=size*1.45,textColor=HexColor(color),wordWrap='CJK'))
    _,height=para.wrap(width,H);assert y-height>=54,(PAGE,text,'bottom overflow');para.drawOn(C,x,y-height);return y-height


def page(title,sub='UI·저장 설계 검토 / 실제 제품·DB·EXE 미변경 / 합성 자료만 사용'):
    global PAGE
    PAGE+=1;C.setFillColor(HexColor('#F8FAFC'));C.rect(0,0,W,H,fill=1,stroke=0)
    p(title,48,H-36,1824,38,'B');p(sub,48,H-100,1824,21,color='#475467')


def end():
    C.setFillColor(HexColor('#475467'));C.setFont('P',18);C.drawString(48,22,'업무돌이0.2.41 기준 · 판매 실적 단계5 · 2026.11.22 · DB12는 승인 전 제안');C.drawRightString(1872,22,str(PAGE));C.showPage()


def box(x,y,w,h,title,text,blue=False):
    C.setFillColor(HexColor('#E8F0FF'if blue else'#FFFFFF'));C.setStrokeColor(HexColor('#155EEF'if blue else'#CBD5E1'));C.roundRect(x,y-h,w,h,12,fill=1,stroke=1)
    top=p(title,x+24,y-24,w-48,30,'S')-20;bottom=p(text,x+24,top,w-48,26)
    assert bottom>=y-h+16,(PAGE,title,'card overflow')


def image(name,x,y,w,h):
    path=CAP/(name+'.png');im=Image.open(path);scale=min(w/im.width,h/im.height);iw,ih=im.width*scale,im.height*scale
    C.drawImage(str(path),x+(w-iw)/2,y+(h-ih)/2,iw,ih)


def screen(title,name,sub):
    page(title,sub);image(name,48,64,1824,1006);end()


page('판매 실적 · 판매일보 — 먼저 확인하고, 그다음 확정')
p('출고의 당시 값은 보존하고 판매일은 직접 선택합니다.',64,1020,1792,42,'B')
p('기존 출고를 기준으로 수량·단가·수기 금액을 검수하고, 한 건의 전체 품목을 함께 판매 확정하는 시안입니다.',64,930,1792,28)
box(64,822,560,390,'확인된 업무 기준','판매일 직접 선택<br/>상차/하차 예정일은 참고<br/><br/>출고1건의 전체 품목 확정<br/>정정·취소 사유 필수<br/>이전 값·이력 보존',True)
box(672,822,560,390,'기존 값 재사용','출고 당시 단가/수량<br/>계산 금액 / 수기 최종금액<br/><br/>현재 단가는 비교만<br/>업체·세금 조건별 소계<br/>원출고 변경 시 직접 대조',True)
box(1280,822,576,390,'이번 단계의 경계','실행 가능한 메모리 시제품<br/>실제 제품·DB·EXE 미변경<br/><br/>DB11에 판매 저장 구조 없음<br/>DB12·백업 호환성은 제안<br/>승인 후 실제 연결',True)
p('출고 선택 → 검수 사본 저장 → 전체 품목 판매 확정',64,350,1792,36,'S')
p('각각 직접 누릅니다. 판매 확정은 배송·증빙·AJ·KPP 완료나 입금·정산 완료가 아닙니다.',64,270,1792,28)
p('기준 커밋8fabff2 / 기존 고가시성 라이트·Pretendard·Lucide·8px 그리드 재사용',64,148,1792,23,color='#475467');end()

screen('01  판매일보 — 일별 목록과 선택 기록','daily-overview','1920×1080 Qt 클라이언트 캡처 · 3건/195박스 · 세금 별도2,000,000원과 포함360,000원은 분리')
screen('02  판매일 미정 — 확정 버튼의 조건을 명확하게','draft-date-needed','예정일은 오른쪽 참고 · 판매일은 직접 지정 전까지 미정 · 검수 사본 저장과 판매 확정은 별개')
screen('03  전체 품목 검수 후 직접 판매 확정','ready-to-confirm','판매일을 직접 선택한 시연 · 현재 출고 전체 품목을 함께 확정 · 실제 DB 저장 기능은 아직 미연결')
screen('04  당시 단가·수기 금액과 현재 단가를 구분','correction-price-compare','65박스×14,000원=910,000원 / 수기 최종900,000원 보존 · 현재20,000원으로 자동 재계산하지 않음')
screen('05  원출고 변경 — 이전 판매값은 유지','source-changed','원출고20→25박스가 되어도 판매20박스/300,000원은 유지 · 재확인·사유 정정은 직접 수행')
screen('06  중복 판매 이력이 있는 출고 선택','duplicate-source','같은 출고로 새 판매를 중복 확정하지 않는 제안 · 기존 판매이력 안내 · 후보 불러오기는 아직 판매 확정 아님')
screen('07  취소 기록도 남기고 집계만 분리','cancelled-record','취소는 사유·이력 보존 · 원래 출고·증빙·AJ·KPP는 유지 · 취소 후 재확정 방식은 별도 검토')

page('08  실패·미저장 입력 보호')
image('save-failure',48,210,1272,860);image('unsaved',1344,480,528,550)
box(1344,410,528,250,'작업 경계 유지','저장 실패 시 입력 유지<br/>계속 편집 / 변경 버리기<br/>확정 버튼은 하단 고정')
p('두 상태는 합성 시연입니다. 실제 실패→입력 유지→다시 저장과 이탈 취소는 시제품 검사에서 별도로 확인했습니다.',64,140,1792,25,color='#475467');end()

screen('09  작은 창 — 숫자는 줄이지 않고 스크롤','small-window','1280×800 Qt 클라이언트 참고 캡처 · 1920×1080 배치를 기준으로 검토 · 다른 배율/반응형 확정은 이번 범위 밖')

page('10  실제 저장 경계와 DB12 제안')
box(64,1030,864,365,'현재 DB11에서 확인한 것','Shipment: 출고ID·버전·예정일·품목5필드<br/>reference: 업체/거래처/장소 연결·당시 표시값<br/>calculation: 품목키·당시 단가·수량·수기 금액<br/>applied.confirmed_at은 행 계산 검수 시각<br/><br/>독립 판매일·판매 확정·정정 생명주기는 없음',True)
box(992,1030,864,365,'DB12 전용 구조 제안','sales_records / sales_revisions<br/>sales_source_links / sales_events / sales_meta<br/><br/>금액은 정확한10진 문자열<br/>이전 스냅샷·사유·관련 근거는 불변 이력<br/>원출고 삭제/복원으로 판매 이력 자동 삭제 금지',True)
box(64,630,1792,245,'한 번의 판매 저장 트랜잭션','원출고 관련값·판매revision·중복 출고 연결 검사 → 모든 품목 검증 → head/revision/link/event 함께 저장<br/>중간 실패는 전체rollback·입력 유지. 기존 출고 save나 체크리스트 완료를 자동 호출하지 않습니다.')
box(64,350,1792,225,'구조 변경은 아직 미적용','기존 계산 JSON/메모/상태에 판매값을 숨겨 넣지 않습니다. 실제 ID는 프로그램이 관리하며 사용자는 입력하지 않습니다.<br/>연결 없는 기존 출고는 임의 매칭하지 않고 명시적 기준정보 연결/검수를 거치는 안입니다.');end()

page('11  전환·백업·복원 — 기존 기록을 보존하는 안')
box(64,1030,560,600,'전환 전','명시적 승인<br/>↓<br/>세 모듈 전체 보관본 검증<br/>↓<br/>별도 DB11 안전 백업<br/>↓<br/>트랜잭션 DB12 전환<br/><br/>옛 출고에서 판매 자동 생성 없음',True)
box(672,1030,560,600,'백업 복원','DB12: 당시 판매/이력 복원<br/><br/>DB11 이하: 현재 판매 보존<br/>연결이 다르면 재확인<br/>자동 합치기/금액 덮어쓰기 없음<br/><br/>기존 AJ/KPP·카탈로그·기준정보<br/>신구 복원 경계를 함께 유지',True)
box(1280,1030,576,600,'실패·구 버전','복원 전 현재 전체 자료 보관<br/>부분 실패는 전체 되돌리기<br/>중단 복구도 회귀 검사 필요<br/><br/>구 EXE는 DB12 열기 차단<br/>복귀는 전환 전 보관본 사용<br/>전환 뒤 작업은 별도 보존',True)
p('일지DB1·달력DB2는 유지합니다. 통합 ZIP1 유지 가능성은 실제 구현 전 검증기를 확인해 확정합니다.',64,330,1792,29,'S')
p('이번에 DB11/사용자 백업을 전환하거나 실제 자료를 열지 않았습니다. 위 내용은 구현 승인 전 저장·복원 제안입니다.',64,225,1792,28,color='#9A5700');end()

page('12  검토 결과와 구현 전 승인할 항목')
box(64,1030,864,490,'시제품에서 확인한 것','합성 메모리 모델·실제 Qt 화면<br/>offscreen25개 / Windows25개 통과<br/>판매일·중복·당시값·세금/업체 소계<br/>정정/취소·이력·미저장·실패 입력 보호<br/><br/>제품/DB/엔진 import·네트워크 차단<br/>영구 저장·실제 백업/복원 통과가 아님',True)
box(992,1030,864,490,'사용자에게 확인받을 안','UI 배치와 표시 정보<br/>DB12 전환·신구 백업 보존 정책<br/>확정 필수값과 미연결 출고 처리<br/>원출고 변경 시 기존 소계 유지<br/>일보의 최신 유효revision 집계<br/><br/>취소 후 재확정 방식은 미확정',True)
box(64,500,1792,250,'미검증·이번에 구현하지 않은 것','실제 판매 DB 저장/마이그레이션·프로그램 재실행 보존·실제 백업/복원·새 EXE·다른 PC·Qt200%/Windows125·150%<br/>회사 인쇄양식·회계 매출/수금·분할판매/반품·세액·외부 연동은 임의로 추가하지 않았습니다.')
p('UI 승인 후 실제 저장 구현과 해당 모듈 검사로 진행합니다. 제품·데이터 형식 변경은 승인 전 실행하지 않습니다.',64,165,1792,28,'S');end()
C.save()
reader=PdfReader(PDF);assert len(reader.pages)==PAGE==13
for index,page_obj in enumerate(reader.pages):
    text=page_obj.extract_text();assert len(text)>70,(index,'no text')
(OUT/'sales-step5-pdf-check.json').write_text(json.dumps(dict(file=PDF.name,pages=PAGE,page_size=[W,H],text_extraction=True,synthetic_only=True),ensure_ascii=False,indent=2),encoding='utf-8')
print(str(PDF))
