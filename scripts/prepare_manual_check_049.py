"""Build an isolated, synthetic-only manual kit; never open user stores."""
from datetime import datetime
from pathlib import Path
import hashlib
import html
import json
import os
import shutil
import sqlite3
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ROWS = [
    ('준비', '전용 실행', '새 폴더에 전부 풀고 시험용으로 실행.cmd를 더블클릭합니다. EXE를 직접 열지 않습니다.', '설치·Python 명령 없이 네 모듈 탭이 열림. 보안 정책이 막으면 해제하지 않고 오류와 미실행을 기록.'),
    ('준비', '시험 저장 위치', '임시 작성 목록의 자료 보관 안내와 백업 설정의 저장 위치를 봅니다.', '출고·업무일지·달력·설정·임시본·백업이 이 세트의 시험저장소 안에 있음. 다른 위치라면 즉시 중단.'),
    ('OCR', '한국어 이미지 인식', 'UniOCR에서 시험자료/01_OCR_기본.png를 엽니다.', '한국어·Hello·123을 원문과 비교. 자동 인식과 수동 보정은 메모에 각각 기록.'),
    ('OCR', '두 페이지와 빈 이미지', '02_OCR_두페이지.pdf의 1·2쪽을 확인한 뒤 04_빈이미지.png를 엽니다.', '페이지 전환·원본 크게 보기 가능. 빈 이미지 실패/빈 결과에도 창과 원본은 유지.'),
    ('OCR', '원문 복사', '합성 이미지 인식 결과에서 원문 복사를 누르고 메모장에 붙여 봅니다.', '실제 붙여넣은 문자열 대조. 접근 거부·OLE·RPC 진단은 기능 결과와 별도 기록.'),
    ('출고', '요청서 검수·하차지 지정', '03_출고요청서_합성.png를 OCR 등록합니다. 참고 장소 문구를 선택해 하차지 후보를 확인·적용합니다.', '648+216=864박스. 원문·후보·사용자 보정 구분. 적용만으로 DB 저장·배차 완료되지 않음. 여러 건으로 나뉘면 실제 결과 기록.'),
    ('출고', '검수 저장', '출고 회사를 직접 선택하고 원문을 대조한 뒤 최종 저장합니다. 이 출고는 이후 시험에서 수정하지 않습니다.', '저장된 원본·품목·하차지 확인. 배차 접수·배송·증빙·전표 마감은 자동 완료되지 않음.'),
    ('출고', '기존 합성 출고 조회', '전체 출고에서 QA-합성거래처 A와 QA-방문수령 B를 확인합니다. 기준값.txt의 일자도 선택해 봅니다.', 'A=12박스, B=3박스. 방문의 배차 항목은 해당 없음. 조회 날짜 때문에 사라진 것과 저장 누락 구분.'),
    ('출고', '필수 표시·미정·휠', '수동 신규 창에서 필수 빨간 *를 봅니다. 고객·회사를 비우고 메모 QA-출고임시-B0를 씁니다. 날짜는 미정 유지. 입력칸 위에서 휠을 굴립니다.', '필수 미충족은 임시 저장으로 표시. 선택하지 않은 숫자·날짜·목록 값이 호버 휠로 바뀌지 않음.'),
    ('출고', '임시 저장', '앞 창의 임시 저장을 직접 누르고 닫습니다.', '메모를 보관하되 정식 출고·체크리스트 완료는 늘지 않음. 자동 저장이라고 가정하지 않음.'),
    ('출고', '이어 쓰기·이탈 보호', '임시 작성 목록에서 QA-출고임시-B0를 찾아 이어 씁니다. 메모를 더 쓴 뒤 닫기를 취소합니다. 추가 입력을 지워 B0 원래 값으로 임시 저장합니다.', '이어 쓰기는 입력 복원만 수행. 닫기 취소로 입력 유지. 정상 저장과 업무 완료 구분.'),
    ('기준정보', '거래처 연결 전 장소', '납품 장소 추가에서 거래처를 고르지 않고 주소 QA-연결전장소-B0와 담당자 QA를 입력해 임시 저장합니다.', '연결 전 입력 보관. 정식 장소나 거래처 연결을 자동 생성하지 않음.'),
    ('기준정보', '연결 전 장소 이어 쓰기', '임시 작성 목록에서 장소를 이어 씁니다. 주소·담당자를 확인하고 닫습니다.', '기존 거래처·장소를 자동 선택하지 않음. 필수 값이 없으면 계속 임시 상태.'),
    ('기준정보', '연결 전 단가', '단가 화면에서 거래처·제품을 연결하지 않고 메모 QA-연결전단가-B0와 입력 가능한 값만 적어 임시 저장한 뒤 이어 씁니다.', '입력한 값 유지. 현재 단가·과거 출고 금액에 자동 반영하지 않음.'),
    ('KPP', '미완성 출납 보관', 'KPP 출납 신규에서 메모 QA-KPP임시-B0만 입력해 임시 저장하고 이어 씁니다.', '날짜·업체·거래처·장소·종류·규격·정수수량 부족은 임시. 정식 출납·잔량을 자동 생성하지 않음.'),
    ('업무일지', '초기 할 일과 기록', '할 일 3건, 2026-11-24 기록 2건, 2024-02-29 기록 1건을 봅니다.', '할 일 중 QA-할 일 완료 표시 예시만 완료. 날짜별 여러 기록이 보임.'),
    ('업무일지', '할 일 임시 저장', '할 일에 QA-할일임시-B0를 입력하고 임시 작성 메뉴의 임시 저장을 누릅니다. 정식 추가는 누르지 않습니다.', '임시 목록에 보관되며 정식 할 일 3건과 완료 상태 유지.'),
    ('업무일지', '할 일 이어 쓰기', '입력을 비우거나 다른 화면으로 이동한 뒤 임시 작성 목록/불러오기에서 이어 씁니다.', 'QA-할일임시-B0 복원. 완료 체크가 자동으로 켜지지 않음.'),
    ('업무일지', '직접 기록 임시 저장', '새 기록에 QA-일지임시-B0와 두 번째 줄을 쓰고 임시 작성 메뉴로 임시 저장합니다.', '같은 날짜의 기존 2건을 덮어쓰지 않음. 줄바꿈 보관.'),
    ('업무일지', '일지 이어 쓰기·보호', '직접 기록 임시본을 이어 쓰고 추가 문장을 쓴 뒤 날짜/화면 이동을 취소합니다. 추가 문장을 지워 B0 원래 값으로 임시 저장합니다.', '날짜 이동 취소로 입력 유지. 저장 실패가 나타나면 문구·보존 여부 기록, 강제 오류 유발은 하지 않음.'),
    ('업무일지', '정식 추가·수정·완료 해제', 'QA-정식할일을 추가·수정·완료·해제하고, QA-정식기록을 별도 저장·수정합니다.', '변경 즉시 저장. 기존 완료 예시와 기존 기록 유지. 모두 합성 값만 사용.'),
    ('달력', '월·주·일 전환', '2026-11-24의 월력·주력·일력을 봅니다. 이어 2020-02-29를 봅니다.', '11/24는 24건, 완료 8건. 주력 월~일 가로 7열·각 열 스크롤. 빈 날짜 안내 정상.'),
    ('달력', '미완성 일정 임시 저장', '새 일정에서 제목은 비우고 내용 QA-달력임시-B0, 날짜 2026-12-15, 분홍을 선택해 임시 저장합니다.', '제목 *와 임시 저장 상태 명확. 정식 일정/완료를 생성하지 않음.'),
    ('달력', '이어 쓰기·미저장 보호', '달력 임시본을 이어 씁니다. 본문·날짜·분홍을 확인하고 추가 수정 후 닫기를 취소합니다. 추가 문장을 지워 B0 원래 값으로 임시 저장합니다.', '색상·날짜·본문 유지. 닫기 취소로 입력 유지, 자동 완료 없음.'),
    ('달력', '정식 저장·회차별 완료', 'QA-색상저장확인을 2026-11-24, 분홍으로 새 등록하고 완료·해제를 직접 누릅니다.', '정식 저장과 완료는 별개. 목록·상세·색상이 일치하고 원문 제목 유지.'),
    ('달력', '반복·과거 완료', 'QA-매월15일의 2026-11-15 노랑·완료와 12/15 미완료를 봅니다. 12월부터 파랑으로 변경합니다.', '11월 노랑·완료 보존, 12월 이후 파랑. 2028-02-29 말일 및 격월 기준도 기준값과 대조.'),
    ('재실행', 'B0 저장 확인', '모든 편집창을 정리하고 X로 앱을 닫아 실행기 종료를 기다립니다. 같은 시험용으로 실행.cmd로 다시 엽니다.', '네 모듈의 정식 수정·완료 상태와 7종 임시본(출고/장소/단가/KPP/할 일/일지/달력) B0가 유지. 누락은 실패/확인 필요 기록.'),
    ('백업', 'B0 전체 백업 생성', '홈의 공통 백업에서 지금 전체 백업을 누릅니다. 임시 저장도 먼저 끝내고 백업 생성 시각·파일명을 메모합니다. 이 파일을 B0라 부릅니다.', '출고·업무일지·달력과 임시 작성 포함. 백업 경로도 시험저장소 안. 생성 완료만으로 복원 통과 처리하지 않음.'),
    ('백업', '파일 선택·무결성', '방금 만든 B0 통합 백업을 파일 선택하여 무결성 검사하고 포함 모듈·생성 시각을 봅니다.', '검사 성공. 실제 업무 백업·다른 PC에서 만들어 온 백업은 선택하지 않음. 검증 실패 시 복원하지 않음.'),
    ('복원 준비', 'B1 정식 값 변경', 'QA-합성거래처 A 메모를 QA-복원전-B1로 바꾸고, QA-추가 기록 준비 할 일을 완료, 11/24에 QA-복원전-B1 일지를 추가, QA-색상저장확인을 완료로 바꿉니다.', 'B0와 명확히 다른 정식 값. OCR 저장 출고·원본과 기존 완료 예시는 수정하지 않음.'),
    ('복원 준비', 'B1 임시 값 변경', '각 B0 임시본을 이어 써 B0를 B1로 바꿔 임시 저장합니다. 같은 항목을 갱신했는지 임시 목록에서 확인합니다.', '7종 임시본 B1. 단순 입력만 한 값은 백업 대상이라고 가정하지 않음. 별도 사본으로 늘어났다면 실제 수와 내용을 기록.'),
    ('재실행', 'B1 유지', 'X로 정상 종료한 뒤 같은 실행기로 재실행합니다.', 'B1 메모·할 일·일지·달력 완료와 임시본을 대조. B0 백업은 변경되지 않음.'),
    ('복원', '미저장 입력 보호·취소', '일지에 저장하지 않은 문장을 쓰고 B0 복원을 시도합니다. 미저장/복원 확인에서 취소하고 입력이 남는지 봅니다. 이후 시험 문장을 정리합니다.', '취소하면 복원되지 않고 입력 유지. 대화상자의 실제 선택과 결과를 기록.'),
    ('복원', 'B0 명시적 복원', '다시 B0를 선택·검사하고 대상·영향을 읽고 직접 복원을 승인합니다. 재시작 안내를 따릅니다.', '복원 전 보관본 생성. 앱이 재시작하면 다른 창을 동시에 열지 않음. 실패 시 성공으로 기록하지 않고 중단·오류 기록.'),
    ('복원', '정식 자료·원본 대조', 'B0 복원 후 A 메모, 할 일 완료, B1 추가 일지 유무, 분홍 일정 완료를 B0와 비교합니다. OCR 저장 출고의 원본을 다시 엽니다.', 'B1 변경이 사라지고 B0와 일치. OCR 원문·원본·기존 완료 예시·반복 과거 이력 그대로.'),
    ('복원', '임시 자료 대조', '임시 작성 목록에서 7종 임시본을 이어 써 B0의 값·미연결·날짜·색상을 대조합니다.', 'B1이 아닌 B0 복원. 임시본을 정식 저장/완료한 것으로 취급하지 않음.'),
    ('복원', '복원 후 별도 재실행', 'X로 닫아 실행기 종료를 기다린 뒤 다시 같은 실행기로 엽니다.', '네 모듈과 B0 정식·임시 값이 재실행 후에도 유지. 실제 파일 재접근 확인.'),
    ('되돌리기', '복원 전 상태로 돌아가기', '공통 백업에서 이번 B0 복원 직전 만들어진 보관본을 시각으로 확인해 복원 전 상태로 돌아가기를 직접 승인합니다.', '엉뚱한 일일 백업 대신 이번 복원 전 보관본 선택. 정상 복원 뒤 B1 정식·임시 값이 돌아옴.'),
    ('되돌리기', 'B1 재실행 대조', '다시 정상 종료·실행하고 B1 정식 값·7종 임시 값·OCR 원본을 대조합니다.', '한 모듈만 바뀌는 부분 복원 없음. 자동 배차·배송·전표 마감·실제 전송 없음.'),
    ('공통', '테마·작은 창', '시험 설정에서 테마만 다크/라이트로 바꾸고 작은 창을 봅니다. 현재 Windows 배율·해상도를 기록합니다.', '주요 저장·취소·이어 쓰기·백업 버튼 접근 가능. 잘리거나 공간 부족은 공간 제약으로 구분. 배율 변경 필수 아님.'),
    ('결과', '결과 파일 저장', '아래 점검 결과 TXT 저장을 누르고 다운로드된 파일을 메모장으로 열어 환경·항목·메모를 확인합니다.', 'TXT와 합성 오류 화면만 전달. 시험저장소·DB·설정·백업·원본은 보내지 않음. 미실행은 통과가 아님.'),
]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def build():
    stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    work = ROOT / '.local' / ('manual-kit-049-' + stamp)
    kit = work / 'Workdori-0.2.49-다른PC확인세트'
    kit.mkdir(parents=True)
    for key in ('LOCALAPPDATA', 'APPDATA', 'TEMP', 'TMP'):
        folder = work / 'build-profile' / key
        folder.mkdir(parents=True)
        os.environ[key] = str(folder)

    def audit(event, args):
        if event == 'sqlite3.connect' and str(args[0]) != ':memory:':
            if not Path(str(args[0])).resolve().is_relative_to(work):
                raise PermissionError('Only new synthetic kit stores may be opened')
    sys.addaudithook(audit)

    def write(name, content):
        path = kit / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8-sig' if path.suffix == '.txt' else 'utf-8',
                        newline='\r\n' if path.suffix in ('.txt', '.cmd') else '\n')

    package = json.loads((ROOT / '.local/release-step10/package/package-report.json').read_text(encoding='utf-8'))
    archive = ROOT / package['zip']
    assert digest(archive) == package['zip_sha256']
    payload = ROOT / package['release']
    for name, sha in package['files'].items():
        assert digest(payload / name) == sha, name
        if name in ('업무돌이-0.2.49.exe', 'LICENSE.txt') or name.startswith('licenses/'):
            target = kit / '프로그램' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(payload / name, target)
            assert digest(target) == sha
    samples = kit / '시험자료'
    samples.mkdir()
    font = ImageFont.truetype('C:/Windows/Fonts/malgun.ttf', 40)

    def picture(lines, size=(1800, 1500), step=140):
        image = Image.new('RGB', size, 'white')
        draw = ImageDraw.Draw(image)
        for i, line in enumerate(lines):
            draw.text((60, 50 + i * step), line, font=font, fill='black')
        return image
    basic = picture(['유니 OCR 테스트', 'Hello world 123', '한국어 영어 문서 복사'], (1600, 650), 160)
    basic.save(samples / '01_OCR_기본.png')
    basic.save(samples / '02_OCR_두페이지.pdf', save_all=True,
               append_images=[picture(['두 번째 페이지', 'Second page offline'], (1600, 650), 160)])
    Image.new('RGB', (1200, 800), 'white').save(samples / '04_빈이미지.png')
    lines = ['출고요청서', '거래처: 합성 직접 지정', '상차일: 2034-06-21 11:00',
             '상차지: 시험 상차장소 A (실제 주소 아님)', '하차일: 2034-06-22',
             '품목: 합성컵가 수량: 648 단위: 박스', '품목: 합성컵나 수량: 216 단위: 박스',
             '특이사항: 바코드 혼입 방지', '참고 장소: 합성 물류센터 사천']
    picture(lines).save(samples / '03_출고요청서_합성.png')
    write('시험자료/03_출고요청서_원문.txt', '합성 시험용. 실제 주문·주소가 아닙니다.\n' + '\n'.join(lines))

    sys.path.insert(0, str(ROOT / 'src/uni_ocr'))
    import _uni_ui_library  # noqa: F401
    from shipping_store import ShippingStore, Shipment, Item
    from work_journal.store import JournalStore
    from work_calendar.store import CalendarStore
    from work_calendar.rules import Event
    seed = kit / '합성초기자료'
    seed.mkdir()
    store = ShippingStore(seed / 'shipping.sqlite3')
    store.save(Shipment(customer='QA-합성거래처 A', shipping_company='jiwoo', request_date='2026-11-24',
        loading_date='2026-11-25', loading_time='13:00', unloading_date='2026-11-26', arrival_request='10:00',
        loading_place='시험 상차장소 A', unloading_place='시험 하차장소 B', transport='hired',
        items=[Item('시험 종이컵 A', '8', '박스', '6.5온스', '합성 비고'), Item('시험 종이컵 B', '4', '박스', '8온스', '')],
        special='합성 시험용. 실제 배차하지 않습니다.\n도착 전 연락 요청.'))
    store.save(Shipment(customer='QA-방문수령 B', shipping_company='jiwoo', request_date='2026-11-24',
        shipment_type='visit', visit_date='2026-11-25', visit_start='09:00', visit_end='10:00', visit_place='시험 수령장소 B',
        items=[Item('시험 종이컵 C', '3', '박스', '6.5온스', '')], special='실제 수령 없는 합성 자료'))
    assert len(store.list()) == 2
    store.close()
    journal = JournalStore(seed / 'journal.sqlite3')
    for title in ('QA-시험 자료 확인', 'QA-할 일 완료 표시 예시', 'QA-추가 기록 준비'):
        journal.add_todo(title)
    journal.set_done(journal.todos()[1]['id'], True)
    journal.add_entry('2026-11-24', 'QA-첫 번째 합성 업무 기록\n줄바꿈 확인')
    journal.add_entry('2026-11-24', 'QA-같은 날짜의 두 번째 기록')
    journal.add_entry('2024-02-29', 'QA-과거 날짜 조회용 기록')
    journal.close()
    calendar = CalendarStore(seed / 'calendar.sqlite3')
    for i in range(24):
        title = 'QA-아주 긴 일정 제목을 화면에서만 생략하고 실제 제목은 보존하는 합성 일정입니다' if i == 0 else f'QA-달력 일정 {i + 1:02}'
        calendar.add(Event(title, '2026-11-24', ('합성 긴 본문입니다.\n원문과 줄바꿈 유지.\n' * 40) if i == 0 else '합성 자료',
                           color_key=('yellow', 'pink', 'blue', 'green', 'purple', 'orange', 'gray')[i % 7]))
    for occurrence in calendar.occurrences('2026-11-24', '2026-11-24')[2::3]:
        calendar.set_done(occurrence, True)
    calendar.add(Event('QA-매월15일', '2026-01-15', kind='monthly', color_key='yellow'))
    calendar.set_done(next(o for o in calendar.occurrences('2026-11-15', '2026-11-15') if o.event.title == 'QA-매월15일'), True)
    calendar.add(Event('QA-매월말일', '2026-01-01', kind='month_end'))
    calendar.add(Event('QA-격월31일', '2026-01-31', kind='bimonthly'))
    calendar.close()
    for name, version in [('shipping', 13), ('journal', 1), ('calendar', 2)]:
        with sqlite3.connect(seed / (name + '.sqlite3')) as connection:
            assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert connection.execute('PRAGMA user_version').fetchone()[0] == version
    assert {p.name for p in seed.iterdir()} == {'shipping.sqlite3', 'journal.sqlite3', 'calendar.sqlite3'}
    write('시험자료/기준값.txt', '''업무돌이 0.2.49 합성 시험 기준값
실제 업무 자료·주소·연락처·사업자번호를 사용하지 않았습니다.
출고 회사 (주)지우는 기존 선택지를 시험에 쓴 것이며 실제 출고가 아닙니다.

초기 출고 2건:
A: QA-합성거래처 A / 2026-11-25 13:00 상차 / 11/26 도착 요청 10:00 / 8+4=12박스.
B: QA-방문수령 B / 2026-11-25 09:00~10:00 방문 / 3박스 / 배차 해당 없음.
초기 완료·배송·증빙·파레트 실제 출고를 확정하지 않았습니다.
OCR 요청서: 원문 TXT와 이미지 대조. 2034-06-21 11:00 상차 / 06/22 하차.
648+216=864박스. 참고 장소는 상세 주소가 아닙니다. 직접 지정 후보·최종 저장은 별도 조작.
수동 보정한 결과를 자동 인식 성공으로 보고하지 마세요.

초기 할 일 3건 중 QA-할 일 완료 표시 예시만 완료.
일지 2026-11-24 2건 / 2024-02-29 1건.
달력 2026-11-24 24건 중 8건 완료, 7색·긴 제목·긴 본문 포함.
QA-매월15일: 11월 노랑·완료 / 12월 노랑·미완료 (수정 전).
QA-매월말일: 2028-02-29. QA-격월31일 기준 2026-01-31 → 03/31·05/31·11/30.
빈 날짜 2020-02-29. 날짜는 PC의 오늘이 아니라 지정한 날짜를 직접 선택합니다.

B0는 사용자가 7종 임시본과 정식 저장을 확인한 뒤 이 PC에서 직접 만든 통합 백업입니다.
B1은 B0 이후 변경한 합성 값입니다. 점검표의 B0/B1은 임의의 업무 상태가 아니라 대조용 이름입니다.
복원 후 B0, 복원 전 상태로 돌아간 후 B1인지 각각 값으로 비교하세요.
생성·무결성 검사만으로 실제 복원 통과를 기록하지 마세요.
초기 자료는 다시 실행해도 덮어쓰지 않습니다. 재시험은 기존 폴더를 남기고 새 폴더에 압축을 풉니다.
''')
    ps = (ROOT / 'scripts/manual_check_049_launcher.txt').read_text(encoding='utf-8')
    ps = ps.replace('__EXE_HASH__', package['exe_sha256'].upper()).replace('__SEED_HASHES__', ';'.join(
        "'" + p.name + "'='" + digest(p).upper() + "'" for p in sorted(seed.glob('*.sqlite3'))))
    inline = ' '.join(line.strip() for line in ps.splitlines() if line.strip())
    assert len(inline) < 7600 and '"' not in inline and 'ExecutionPolicy' not in inline
    write('시험용으로 실행.cmd', '@echo off\nsetlocal DisableDelayedExpansion\nchcp 65001 >nul\nset "WD_MANUAL_KIT=%~dp0"\necho 업무돌이 0.2.49 합성 시험 전용입니다. 종료 후 이 창도 닫힙니다.\n"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoLogo -NoProfile -NonInteractive -Command "' + inline + '"\nif errorlevel 1 (\n pause\n exit /b 1\n)\nexit /b 0\n')
    (work / 'launcher.ps1').write_text(ps, encoding='utf-8-sig')
    write('먼저 읽기.txt', '''업무돌이 0.2.49 — 다른 PC 확인 세트

1. ZIP 전체를 새 로컬 폴더에 풀어 주세요. 압축 안에서 실행하지 마세요.
2. 점검표.html을 열고, 시험용으로 실행.cmd를 더블클릭하세요.
   프로그램 폴더의 EXE를 직접 실행하면 시험 저장소 보호가 적용되지 않습니다.
3. 같은 실행기로 다시 열면 입력을 지우지 않고 이어 씁니다.
4. 닫기 X로 정상 종료하고 실행기 창이 닫힌 뒤 다시 실행하세요.
5. 점검표에서 실제 결과를 선택하고 점검 결과 TXT 저장을 누르세요.
   다운로드 파일을 메모장으로 열어 기록을 확인한 뒤 TXT와 합성 오류 화면만 보내 주세요.

Python 설치·관리자 실행·명령 입력·온라인 계정·다운로드가 필요하지 않습니다.
Python이 이미 있는 PC라면 삭제하지 말고 설치됨으로 기록하세요.
회사의 보안 정책이 실행을 막으면 해제·우회하지 말고 오류와 미실행을 기록하세요.
인터넷 없이 사용하도록 준비했지만, 연결을 끊었다고 직접 확인한 경우에만 오프라인으로 기록하세요.

전용 실행기는 DB·설정·임시본·첨부·백업·임시 폴더를 이 세트의 시험저장소에 지정합니다.
이는 운영체제의 격리 기능은 아닙니다. 파일 선택창에서 실제 문서·DB·개인 백업을 열지 마세요.
실제 업무 프로그램은 먼저 정상 종료하고, 자동 실행·전역 단축키·저장 경로 설정은 바꾸지 마세요.
캡처 시험 단축키는 이 시험 설정에서만 Ctrl+Alt+Shift+F10으로 분리합니다.

시험이 시작된 폴더를 이동/이름 변경하면 실행을 중단합니다. 기존 폴더를 보존하고 새로 풀어 주세요.
두 실행기를 동시에 실행하지 마세요. 재시험도 기존 시험저장소를 삭제·덮어쓰지 말고 새 폴더에서 하세요.
합성초기자료는 손대지 마세요. 임시본·백업은 경로에 연결되므로 다른 PC에서 만든 것을 넣지 않았습니다.
백업은 이 PC에서 직접 생성하고 같은 시험저장소에만 복원합니다. 실제 자료 복원·다른 PC 이관 시험이 아닙니다.

앱이 복원 후 스스로 재시작하면 실행기를 새로 열지 말고 그 창을 사용하세요.
백업/복원 중 강제 종료·파일 삭제·디스크 가득 채우기는 하지 마세요.
저장·백업·복원 실패 시 성공으로 표시하지 말고 오류와 입력 보존 여부를 적어 주세요.

시험 자료만 포함한 별도 세트입니다. 기존 실사용 ZIP·배포 EXE와 제품 소스는 변경하지 않았습니다.
다른 PC·Python 미설치 클린 PC에서의 실제 동작은 이 점검으로 사용자가 확인할 범위입니다.
기존 RPC 진단 원인·간헐 복원 접근 거부 원인은 미확정이며, 기능 통과와 별도로 기록합니다.
''')
    source = (ROOT / 'docs/qa/manual-check-0.2.32.html').read_text(encoding='utf-8')
    css = source[source.index('<style>') + 7:source.index('</style>')]
    js = source[source.index('<script>') + 8:source.index('</script>')].replace('0.2.32', '0.2.49')
    def esc(value): return html.escape(value, quote=True)
    table = ''
    names = []
    for i, (group, title, action, expected) in enumerate(ROWS, 1):
        name = f'{i:02}. {group} - {title}'
        names.append(name)
        options = ''.join('<option>' + s + '</option>' for s in ('미실행', '통과', '실패', '확인 필요', '공간 제약'))
        table += f'<tr data-name="{esc(name)}"><td class="number">{i:02}</td><td><small>{esc(group)}</small><strong>{esc(title)}</strong><p>{esc(action)}</p><p class="expected">기대: {esc(expected)}</p></td><td><select aria-label="{esc(title)} 결과">{options}</select><textarea aria-label="{esc(title)} 메모" placeholder="실제 값·오류·수동 보정·백업 시각을 기록"></textarea></td></tr>'
    fields = '<label>PC 구분(개인 이름 제외)<input id="pc"></label>'
    for ident, title, choices in [('os', 'Windows', ['미확인', 'Windows 10 64비트', 'Windows 11 64비트', '기타']), ('python', 'Python 설치 여부', ['미확인', '직접 확인 - 미설치', '설치되어 있음']), ('network', '인터넷 상태', ['미확인', '연결됨', '연결 안 됨'])]:
        fields += f'<label>{title}<select id="{ident}">' + ''.join('<option>' + x + '</option>' for x in choices) + '</select></label>'
    fields += '<label>현재 화면 배율<input id="dpi" placeholder="예:100%"></label><label>해상도<input id="resolution" placeholder="예:1920×1080"></label>'
    page = '''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline';img-src 'self' data:;connect-src 'none'"><title>업무돌이 0.2.49 다른 PC 점검표</title><style>''' + css + '''</style><main><div class="kicker">합성 자료 전용 · Python 설치 없이 직접 확인</div><h1>업무돌이 0.2.49 다른 PC 점검표</h1><section class="panel safe"><b>새 폴더에 모두 풀기 → 시험용으로 실행.cmd → 점검 → TXT 저장</b><p>EXE를 직접 실행하지 마세요. 실제 DB·문서·설정·백업은 열지 않습니다. <a href="먼저 읽기.txt">먼저 읽기</a> · <a href="시험자료/기준값.txt">자료 기준값</a></p><p>반복 재실행은 같은 실행기를 사용합니다. 시작한 시험 폴더는 이동하지 않습니다. 이 실행기는 저장 위치를 분리하며 운영체제 격리 기능은 아닙니다. 백업은 이 PC에서 직접 만들고 같은 시험 저장소에만 복원합니다.</p><div class="scope">모든 결과는 미실행으로 시작합니다. 실제 자동 인식·수동 수정·기능 성공·RPC 진단을 구분하세요. 미실행·공간 제약·확인 필요는 통과가 아닙니다.</div></section><section class="panel"><h2>확인 환경</h2><div class="fields">''' + fields + '''</div><p>Python을 삭제하거나 보안 정책을 우회하지 마세요. 설치 여부가 불명확하면 미확인으로 둡니다.</p></section><section class="panel"><h2>순서대로 확인</h2><p>B0=직접 만든 기준 백업, B1=그 이후 변경한 합성 값입니다. 생성을 넘어 복원·재실행·값 대조까지 확인합니다. 같은 세트에서 재시험할 때 초기 건수는 달라집니다.</p><table><thead><tr><th>번호</th><th>조작과 기대 결과</th><th>실제 결과</th></tr></thead><tbody>''' + table + '''</tbody></table></section><section class="panel"><h2>전체 메모</h2><textarea id="overall" placeholder="실패 순서·오류·미검증. 실제 업무 자료나 개인 정보 제외"></textarea><p>입력은 이 브라우저 탭에만 있습니다. 서버 전송·자동 저장은 없습니다. TXT를 내려받아 메모장에서 확인하세요. DB·시험저장소·프로필·백업은 보내지 마세요.</p></section></main><div class="bar"><span id="counts">미실행</span><button onclick="window.print()">인쇄</button><button class="primary" id="save">점검 결과 TXT 저장</button></div><script>''' + js + '</script></html>'
    write('점검표.html', page)
    write('점검표_인쇄용.txt', '업무돌이 0.2.49 다른 PC 점검표\n먼저 읽기.txt의 보호 기준을 먼저 확인하세요.\n상태: 미실행 / 통과 / 실패 / 확인 필요 / 공간 제약\n환경: PC구분 / Windows / Python 설치 여부 / 배율 / 해상도 / 인터넷\n\n' + '\n\n'.join(f'{i:02}. {group} — {title}\n조작: {action}\n기대: {expected}\n상태: 미실행\n메모:' for i, (group, title, action, expected) in enumerate(ROWS, 1)))
    meta = dict(work=str(work), kit=str(kit), stamp=stamp, source_zip=str(archive),
                source_zip_sha256=package['zip_sha256'], exe_sha256=package['exe_sha256'], checklist_items=len(ROWS),
                payload_baseline=package['files'])
    (work / 'checklist-script.js').write_text(js, encoding='utf-8')
    (work / 'checklist-rows.json').write_text(json.dumps(names, ensure_ascii=False), encoding='utf-8')
    (ROOT / '.local/manual-kit-049-latest.json').write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({key: meta[key] for key in ('work', 'kit', 'checklist_items')}, ensure_ascii=False))


if __name__ == '__main__':
    build()
