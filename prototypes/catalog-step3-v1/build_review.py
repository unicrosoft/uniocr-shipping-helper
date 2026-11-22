"""Build a review document from this isolated synthetic preview only."""
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from PIL import Image, ImageOps, ImageDraw
import pypdfium2 as pdfium
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
CAP = ROOT/'output/catalog-step3-v1'
OUT = ROOT/'output/pdf'
OUT.mkdir(parents=True, exist_ok=True)
PDF = OUT/'업무돌이_출고품목_계산_당시단가_설계시안_2026-11-22.pdf'
for name, weight in [('P','Regular'),('PS','SemiBold'),('PB','Bold')]:
    pdfmetrics.registerFont(TTFont(name, str(CAP/f'Pretendard-{weight}.ttf')))
W,H=1920,1080
C=canvas.Canvas(str(PDF),pagesize=(W,H))
C.setTitle('업무돌이 | 출고 품목 선택·계산·당시 단가 보존 설계안')
C.setAuthor('Workdori design review')
PAGE=0
TEXT=[]


def paragraph(text,x,y,width,size=26,color='#182230',font='P',leading=None):
    """Top-down paragraph and explicit bounds checks."""
    style=ParagraphStyle('p',fontName=font,fontSize=size,leading=leading or size*1.45,
                         textColor=HexColor(color),wordWrap='CJK',spaceAfter=0)
    p=Paragraph(text,style)
    ww,hh=p.wrap(width,H)
    assert x>=0 and x+width<=W and y-hh>=35,(PAGE,text,y,hh)
    p.drawOn(C,x,y-hh)
    TEXT.append(dict(page=PAGE,top=y,bottom=y-hh,text=text))
    return y-hh


def page(title,subtitle='승인 전 검토 · 합성 자료만 사용 · 제품/DB/EXE 미변경'):
    global PAGE
    PAGE+=1
    C.setFillColor(HexColor('#F8FAFC'));C.rect(0,0,W,H,fill=1,stroke=0)
    paragraph(title,40,1054,1570,30,font='PB')
    paragraph(f'{PAGE:02}',1760,1053,110,25,color='#155EEF',font='PS')
    paragraph(subtitle,40,1005,1810,20,color='#475467')
    C.setStrokeColor(HexColor('#CBD5E1'));C.line(40,960,1880,960)


def end():
    paragraph('업무돌이 단계 3 · 2026.11.22',40,65,1500,17,color='#475467')
    C.showPage()


def box(x,top,w,h,title,body,accent=False):
    C.setFillColor(HexColor('#E8F0FF' if accent else '#FFFFFF'))
    C.setStrokeColor(HexColor('#155EEF' if accent else '#CBD5E1'))
    C.roundRect(x,top-h,w,h,10,fill=1,stroke=1)
    y=paragraph(title,x+24,top-24,w-48,29,font='PS')-24
    y=paragraph(body,x+24,y,w-48,25)
    assert y>=top-h+20,(PAGE,title,'overflow')


def screenshot(title,filename,caption):
    page(title,caption)
    im=Image.open(CAP/filename)
    scale=min(1840/im.width,880/im.height)
    sw,sh=im.width*scale,im.height*scale
    C.drawImage(str(CAP/filename),(W-sw)/2,65+(880-sh)/2,sw,sh)
    end()


page('출고 품목 선택·계산·당시 단가 보존', 'UI 시안 + 저장 설계 / 기준: 업무돌이 0.2.38 · 출고 3.56 · DB9 / Windows Qt 100%')
paragraph('현재 단가가 바뀌어도, 과거 출고의 적용값은 그대로',64,916,1780,43,font='PB')
paragraph('기존 품목 표를 유지하고 선택 행에서 계산합니다. 선택 당시 기준, 계산값, 사용자 정정값을 나누어 보관하는 안입니다.',64,833,1780,29)
box(64,726,570,294,'1  제품 후보 선택','현재 출고의 선택 행에만 반영합니다.<br/>현재 입력과 후보를 비교하고<br/>수량·기존 단위는 유지합니다.',True)
box(674,726,570,294,'2  현재 행 계산 반영','편집 사본에만 반영합니다.<br/>수기 금액을 자동 덮어쓰지 않습니다.<br/>최종 출고 저장과는 별개입니다.',True)
box(1284,726,570,294,'3  출고 저장','기존 저장 절차에 연결할 제안입니다.<br/>출고·계산 근거·이력을 함께 보관하고<br/>배차·배송·증빙 완료는 바꾸지 않습니다.',True)
paragraph('이번 제출 범위',64,368,1780,29,font='PS')
paragraph('합성 메모리 시제품 · 화면 캡처 · DB10 확장 제안 · 기존 출고 연결/백업/복원 검토<br/>실제 제품 코드, 업무 DB, 원문, 설정, 정식 EXE는 변경하지 않았습니다.',64,315,1780,28)
paragraph('DB10은 승인 전 제안입니다. 이번 시제품의 저장은 메모리에만 보관되며 종료 후 초기화됩니다.',64,168,1780,27,color='#9A5700',font='PS')
end()

screenshot('01  기존 품목 표 + 선택 행 계산 + 출고 전체 요약','normal.png','65박스 + 80박스 → 총 145박스 / 품목별 적재 기준으로 2판 + 25박스 / 제품 금액과 운송비 구분')

page('02  제품 선택은 현재 행의 후보 선택', '제품 후보는 자동 선택하지 않음 / 기존 수량·단위를 유지 / 적용 전에 변경 전후 비교')
C.drawImage(str(CAP/'product-picker.png'),64,167,1000,700)
box(1110,904,746,280,'명시적 선택 후 반영','제품·규격·현재 단가·적재 기준을 비교합니다. 품명과 규격을 바꾸기 전 현재 입력을 보여줍니다. 다른 출고에는 전파하지 않습니다.')
box(1110,600,746,290,'수량의 의미를 바꾸지 않음','기존 1,000개를 제품 선택만으로 1,000박스로 변환하지 않습니다. 미정 단위는 사용자가 확인합니다. 선택 취소 시 현재 행은 그대로입니다.')
paragraph('시제품에는 선택 후 상태를 캡처했습니다. 처음 열 때는 선택된 제품이 없습니다.',1110,269,730,24,color='#475467')
end()

screenshot('03  현재 단가 변경 → 과거 출고 적용값 유지','changed.png','선택 당시 15,000원 / 현재 기준 20,000원 / 기존 출고는 15,000원과 원래 금액 유지')

page('04  단가 비교와 재적용은 별도 조작', '조회나 현재 단가 변경만으로 과거 출고를 다시 계산하지 않음')
C.drawImage(str(CAP/'price-comparison.png'),64,281,980,540)
box(1090,907,766,306,'서로 다른 세 가지 값','선택 당시 기준 단가<br/>이번 출고에 사용한 적용 단가<br/>현재 기준정보의 단가<br/><br/>수기 정정 금액도 별도로 유지합니다.')
box(1090,577,766,340,'갱신도 사용자가 직접','현재 단가를 후보로 가져오기<br/>→ 현재 행에 계산 반영<br/>→ 마지막 출고 저장<br/><br/>현재 기준을 보았다는 이유로 저장 당시 확인 상태를 초기화하지 않습니다.',True)
end()

screenshot('05  수량 변경 시 수기 금액·준비수량 보호','manual.png','65→70박스 / 계산 제안 980,000원 / 수기 금액 900,000원 유지 / 이전 준비수량은 재확인 표시')
screenshot('06  미정은 0으로 바꾸지 않고 부분 합계를 명시','missing.png','수량 표현식 자동 해석 금지 / 적재 기준 미정 분리 / 미검수 행이 있으면 확인된 행만 집계')
screenshot('07  세금 조건이 다르면 소계를 분리','mixed.png','포함 975,000원 / 별도 640,000원 / 전체 금액 합계 보류 / 부가세·청구액 자동 확정 없음')

page('08  저장 설계 — Item 5개 필드를 보호하는 DB10 제안')
box(64,913,860,310,'현재 DB9에서 확인한 경계','Item은 품명·수량 문자열·단위·규격·비고입니다.<br/>기존 요청문이 이 5개 필드를 엄격히 검증합니다.<br/>품목은 저장 때 행 순서대로 재삽입됩니다.<br/>현재 단가는 아직 출고 당시 값이 아닙니다.')
box(964,913,892,310,'제안: 출고 소유의 계산 스냅샷','기존 Item은 유지합니다.<br/>출고별 별도 계산 자료 + 내부 안정 행 키를 둡니다.<br/>행 추가·삭제·복구·순서 변경과 함께 이동합니다.<br/>출고·계산·변경 이력을 같은 트랜잭션에 저장합니다.',True)
box(64,579,860,365,'당시 값으로 보관할 내용','제품/거래처/가격 출처와 필요한 당시 값<br/>선택 당시 단가·세금 조건·적재 기준<br/>적용 단가·계산 금액·수기 최종 금액·메모<br/>수량/단위와 확인 기준·미확인 후보<br/>전체 준비 계산값·수기 준비수량과 그 근거')
box(964,579,892,365,'기존 출고는 그대로','부속 자료가 없는 기존 출고는 정상 조회합니다.<br/>이름이 같다는 이유로 제품·가격을 연결하지 않습니다.<br/>사용자가 선택한 때부터 현재 출고에만 연결합니다.<br/>과거 조회는 현재 단가 JOIN으로 채우지 않습니다.<br/>원문·기존 이력은 다시 쓰지 않습니다.')
paragraph('제안 표: shipment_calculations / 계약 버전 1. 구체 필드·검증·이력 호환은 설계 문서 참조. 실제 DB 변경 없음.',64,151,1780,24,color='#475467')
end()

page('09  백업·형식 전환·옛 백업 복원 제안')
paragraph('전환 전 전체 백업 + 별도 SQLite 안전 백업 → 무결성 확인 → 트랜잭션 전환 → 재검증',64,912,1780,31,font='PS')
box(64,809,860,300,'DB9 → DB10 전환','새 부속 표만 추가하고 기존 출고·품목·이력은 보존합니다. 자동 연결/소급 계산은 없습니다. 실패하면 원래 DB9로 rollback합니다. 구 EXE는 DB10 열기를 거부해야 합니다.')
box(964,809,892,300,'기존 통합 백업과의 관계','출고·업무일지·달력·설정의 ZIP 역할은 유지합니다. 업무일지 DB1·달력 DB2는 변경하지 않습니다. 복원 전 전체 보관본과 실패 rollback도 유지합니다.')
box(64,485,860,303,'DB10 / DB9 백업 복원','DB10은 당시 계산 자료까지 그대로 복원합니다.<br/>DB9는 백업 당시 카탈로그를 복원하고 출고 계산은 빈 상태로 시작합니다. 현재 스냅샷을 옛 출고에 이식하지 않습니다.')
box(964,485,892,303,'DB8 이하 백업 복원','승인된 현재 카탈로그 보존 정책을 유지합니다. 연결 기준이 없으면 확인 필요입니다. 출고 계산은 빈 상태이며 새 단가로 자동 연결하지 않습니다.')
paragraph('위 항목은 설계 검토입니다. 실제 migration·백업 생성·복원·재실행은 승인 후 시험 DB에서 검증해야 합니다.',64,134,1780,25,color='#9A5700',font='PS')
end()

page('10  이번에 검증한 것과 아직 검증하지 않은 것')
box(64,916,860,500,'시제품 검사 13건 통과','현재 가격 변경 후 당시 값 유지<br/>제품 후보 / 행 반영 / 메모리 보관 분리<br/>수기 단가·금액·이전 계산 근거 보호<br/>미정·0·소수·혼합세금·거래처 변경<br/>행 키·재정렬·제거 취소·선택 취소<br/>저장 실패 시 입력 유지·미저장 이탈 보호<br/><br/>독립 메모리·Qt 시제품 검사입니다. 실제 제품 저장·재실행 통과를 뜻하지 않습니다.',True)
box(964,916,892,500,'미실행 / 공간 제약','Windows Qt 100%, client 1920×1009를 검토했습니다. 전체 데스크톱 캡처는 아닙니다.<br/><br/>960×700은 공간 부족이 남아 있습니다. 작은 창 사용성 통과로 처리하지 않습니다.<br/><br/>Qt200%, 다른 PC, 실제 DB10 전환·저장·재실행·백업/복원·제품 연동은 미실행입니다. RPC 진단 원인도 이번에 조사하지 않았습니다.')
paragraph('구현 전 검토할 제안',64,353,1780,31,font='PS')
paragraph('UI와 세 저장 경계 · DB10 별도 스냅샷 · 옛 백업 복원 정책<br/>선택적 계산 미확인 상태 저장 · 정확 소수/임의 반올림 없음 · 혼합세금 소계 분리<br/>승인 후 해당 모듈을 먼저 검증하고 전체 통합은 마지막에 진행합니다.',64,290,1780,29)
paragraph('이번에는 새 EXE를 빌드하지 않았으며 기존 배포본을 보존했습니다.',64,123,1780,26,color='#155EEF',font='PS')
end()
C.save()

reader=PdfReader(str(PDF))
assert len(reader.pages)==PAGE
assert all(len(p.extract_text().strip())>15 for p in reader.pages)
render=OUT/'catalog-step3-review-render';render.mkdir(exist_ok=True)
doc=pdfium.PdfDocument(str(PDF))
thumbs=[]
for i,p in enumerate(doc):
    im=p.render(scale=0.6).to_pil().convert('RGB')
    im.save(render/f'page-{i+1:02}.png')
    tile=Image.new('RGB',(600,370),'#e2e8f0')
    thumb=ImageOps.contain(im,(590,335))
    tile.paste(thumb,((600-thumb.width)//2,4))
    ImageDraw.Draw(tile).text((12,348),f'Page {i+1}',fill='#182230')
    thumbs.append(tile)
sheet=Image.new('RGB',(1800,370*((PAGE+2)//3)),'#cbd5e1')
for i,t in enumerate(thumbs):sheet.paste(t,((i%3)*600,(i//3)*370))
sheet.save(render/'contact-sheet.png')
(render/'render-check.json').write_text(json.dumps(dict(pages=PAGE,paragraphs=len(TEXT),
    text_extraction='all pages nonempty',pdf=str(PDF)),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(pdf=str(PDF),pages=PAGE,render=str(render)),ensure_ascii=False))
