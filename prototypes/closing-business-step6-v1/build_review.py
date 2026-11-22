"""Review PDF from isolated synthetic Qt captures, not a company print form."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from uni_ui.design.assets import read_resource
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from pypdf import PdfReader
from PIL import Image

CAP=ROOT/'output/closing-business-step6-v1';OUT=ROOT/'output/pdf';OUT.mkdir(parents=True,exist_ok=True)
PDF=OUT/'업무돌이_6단계_월간마감_운송비_AJ_UI_설계_2026-11-22.pdf'
for key,weight in [('P','Regular'),('S','SemiBold'),('B','Bold')]:
    local=CAP/f'Pretendard-{weight}.ttf';local.write_bytes(read_resource('fonts/Pretendard-'+weight+'.ttf'))
    pdfmetrics.registerFont(TTFont(key,str(local)))
W,H=1920,1200;C=canvas.Canvas(str(PDF),pagesize=(W,H));PAGE=0
C.setTitle('업무돌이 단계6 월간 마감·운송비·AJ UI 및 조회 설계');C.setAuthor('Workdori design review')


def p(text,x,y,width,size=26,font='P',color='#182230'):
    para=Paragraph(text,ParagraphStyle('text',fontName=font,fontSize=size,leading=size*1.42,textColor=HexColor(color),wordWrap='CJK'))
    _,h=para.wrap(width,H);assert y-h>52,(PAGE,'paragraph overflow');para.drawOn(C,x,y-h);return y-h


def start(title,sub):
    global PAGE
    PAGE+=1;C.setFillColor(HexColor('#F8FAFC'));C.rect(0,0,W,H,fill=1,stroke=0)
    p(title,48,H-32,1824,38,'B');p(sub,48,H-96,1824,21,color='#475467')


def end():
    C.setFont('P',18);C.setFillColor(HexColor('#475467'))
    C.drawString(48,24,'업무돌이0.2.42 기준 · 2026.11.22 · 합성 UI 시제품 / 제품·DB·EXE 미변경')
    C.drawRightString(W-48,24,str(PAGE));C.showPage()


def card(x,y,w,h,title,body):
    C.setFillColor(HexColor('#FFFFFF'));C.setStrokeColor(HexColor('#CBD5E1'));C.roundRect(x,y-h,w,h,12,fill=1,stroke=1)
    top=p(title,x+24,y-24,w-48,30,'S')-24
    bottom=p(body,x+24,top,w-48,26);assert bottom>=y-h+20,(PAGE,title,'card overflow')


def screen(title,name,sub):
    start(title,sub);path=CAP/(name+'.png');im=Image.open(path)
    scale=min(1824/im.width,1006/im.height);iw,ih=im.width*scale,im.height*scale
    C.drawImage(str(path),48+(1824-iw)/2,62+(1006-ih)/2,iw,ih);end()


start('6단계 · 월간 마감 자료를 먼저 확인하는 화면','사내 검토용부터 진행 / 회사 지정 인쇄 양식은 추후 확정 / 기존 기능을 대체하지 않는 제안')
p('조회 → 근거 확인 → 출력 범위 확인 → 미리보기',48,1010,1824,38,'S')
card(48,906,592,370,'판매 월간','저장한 판매일 기준<br/>당시 단가·수기 최종금액 유지<br/>검수 사본·취소는 합계 제외<br/>업체·세금 구분 소계<br/>원출고 변경은 별도 경고')
card(664,906,592,370,'운송비','제이엘·고쏙 저장 확정 운임<br/>참고 운임과 구분<br/>0원과 미확인 구분<br/>확정일 / 예정일 기준 명시<br/>청구·지급·정산 완료와 구분')
card(1280,906,592,370,'AJ 파레트','기재 / 검수 / 실제 수량 구분<br/>유형·방향별 유효 실제 소계<br/>OCR 후보는 합산하지 않음<br/>변경 후 재확인 상태 표시<br/>KPP 잔량과 자동 합치지 않음')
p('현재 DB12 자료를 읽는 조회 확장으로 설계합니다. 새 마감 상태나 저장 형식은 제안하지 않습니다.',48,464,1824,30,'S')
p('판매 월간은 별도 보기로, 기존 운송비·AJ는 좌우 2영역으로 유지합니다. 화면에 보이는 100건과 출력할 조회 전체는 구분합니다. 조건을 바꾸면 사용자가 조회를 누른 뒤 미리보기를 열 수 있습니다.',48,394,1824,28)
p('검토 요청: 화면 구성 · 자료별 날짜 기준 · 합계와 제외 기준. 회사 양식·실제 인쇄·청구/수금·기간 잠금은 후속 범위입니다.',48,246,1824,28,color='#9A5700');end()
screen('01 · 판매 월간 — 당시 확정값·세금 구분','01-sales-monthly','1920×1080 Qt 클라이언트 / 100% / 합성 자료 / 판매 사본·취소는 목록에서 확인하고 합계 제외')
screen('02 · 운송비와 AJ — 서로 다른 금액·수량의 의미','03-freight-aj','운송업체 선택은 운송비만 적용 / AJ 기재·검수·실제 수량 병기 / 후보와 오래된 확인은 실제 소계 제외 제안')
screen('03 · 조건을 바꾼 상태 — 조회 전 출력 차단','04-pending-query','기존 자료를 새 조건으로 출력하지 않음 / 이전 표시 자료는 보존 / 조회 성공 후 범위 확인 활성')
screen('04 · 출력 대상·범위 직접 확인','06-print-scope','조회 결과 전체 건수와 자료별 날짜 기준 확인 / 선택 행만 출력하는 동작과 구분 / 인쇄가 아닌 미리보기로 이동')
screen('05 · 사내 검토용 미리보기','07-preview','회사 제출 양식 아님 / 고정된 동일 조회 자료 / 실제 인쇄 비활성 / 후보·미확인·제외 사유 명시')
screen('06 · 실제 이동일을 선택한 AJ 조회','08-actual-date','전표 발송일과 실제 이동일 분리 / 날짜 미확인은 별도 경로로 유지 / 누락되었다고 완료 처리하지 않음')
start('기술 검토 · 저장 구조와 검증 범위','제품 구현 전 검토 자료 / 상세 근거: docs/CLOSING-STEP6-DESIGN.md')
card(48,1012,888,398,'기존 구조로 가능한 부분','DB12 판매 최신 이력·당시 값 조회<br/>기존 운임 확정값·증빙 근거 재사용<br/>AJ 원장의 review / actual / 유효성 재사용<br/>읽기 전용 snapshot·페이지·취소·입력 보호 유지<br/>조회만으로 DB 마이그레이션은 필요하지 않음')
card(960,1012,912,398,'실제 연결 때 필요한 작업','판매 기간/거래처별 집계용 읽기 API<br/>AJ 기간 projection과 페이지·근거 조회<br/>동일 snapshot의 전체 결과 미리보기<br/>거래처 이름만으로 자료를 합치지 않음<br/>스키마/새 상태가 필요해지면 별도 승인')
p('검증: 시제품 단독 offscreen 15건 및 Windows 15건 통과. 합성 121건의 화면 페이지와 전체 미리보기를 구분했습니다. 실제 제품 연동·영구 저장·백업/복원·EXE를 검증한 결과는 아닙니다.',48,544,1824,28)
p('첫 Windows 검사 1건은 초기 창 작업영역 조정으로 높이가1061px였으며, 첫 표시 후 기준 크기를 지정하는 검사/캡처 준비를 보완했습니다. 검사 기준은 유지했습니다.',48,400,1824,27)
p('Windows 기능 검사가 끝까지 통과한 실행에서도 기존 RPC 0x8001010d 진단이 표시됐습니다. 내부 원인은 미확정이며 안정성 해결로 보고하지 않습니다.',48,268,1824,27,color='#9A5700')
p('미검증: 실제 업무자료·다른PC·Qt200%/혼합DPI·프린터/회사양식·장기/대량 성능. 현재 제품 코드·DB·개인설정·원문·EXE는 그대로입니다.',48,146,1824,25);end()
C.save();reader=PdfReader(PDF);assert len(reader.pages)==PAGE
assert all(len(p.extract_text() or '')>70 for p in reader.pages)
(CAP/'pdf-check.json').write_text(json.dumps(dict(file=str(PDF),pages=PAGE,page_size=[W,H],synthetic_only=True,text_extraction=True),ensure_ascii=False,indent=2),encoding='utf-8')
print(str(PDF))
