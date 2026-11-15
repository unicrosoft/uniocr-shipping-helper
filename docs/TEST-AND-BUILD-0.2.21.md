# 업무돌이0.2.21 — 달력 테스트·빌드

현재 Windows Python3.12 x64 가상환경과 잠금 의존성/모델을 사용한다. 새 패키지·모델 다운로드가 필요 없다. 실제 업무DB·업무일지DB 대신 격리된 시험 폴더와 합성 자료를 사용한다. GUI 검사는 순서대로 실행한다.

## 관련 검사

```powershell
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
$env:QT_SCALE_FACTOR='2'
try {
    .venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests/test_page.py -q
} finally { Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue }
```

runtime 검사는 이번 모듈 연결과 관련된 실제 구성·탭·미저장 보호·테마·수명·기존 저장을 확인한다. 기존 실제 모델/클립보드 전체 검사와 factory_failure 모델 경로는 이번 선택 검사에서 제외되므로 전체 runtime 또는 OCR 회귀 통과라고 보고하지 않는다. 독립 라이브러리 전체를 반복하지 않는다.

## 소스의 실제 Windows 창 및 별도 프로세스 재실행

첫 출력 폴더는 존재하지 않아야 한다. 검사기는 지정 폴더 밖의 SQLite 연결을 감사 훅으로 차단하며 새 출고/업무일지/달력 시험DB와 시작프로그램 대역을 사용한다.

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-100
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-100 --calendar-phase reopen
$env:QT_SCALE_FACTOR='2'
try {
    .venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-200
    .venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-200 --calendar-phase reopen
} finally { Remove-Item Env:QT_SCALE_FACTOR -ErrorAction SilentlyContinue }
```

`create.json`/`reopen.json`의 passed와 각 확인 결과를 읽는다. 원래 달력 버전·회차 체크·이력을 저장한 후 완전히 별도 프로세스에서 재개방한다. 실제 등록/수정 폼, 삭제 취소/승인, 월/주/일 보기, 다크/라이트, 1920전체 화면·일반 최대화·640×480과 폼의 저장 버튼/대비를 확인한다. 캡처는 실제 제품 QWidget 렌더다.

## 새 통합 EXE

기존 배포를 보존하고 별도 폴더를 사용한다. 이미 같은 폴더가 있으면 다른 새 이름을 지정한다.

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.21-calendar-release -Modules menu
./scripts/verify-work-calendar.ps1 -Release releases/Workdori-0.2.21-calendar-release
.venv/Scripts/python.exe scripts/verify_workdori_icon.py --release releases/Workdori-0.2.21-calendar-release
```

검증 스크립트는 EXE 지문을 확인하고 개발환경 PATH·Python 관련 환경변수를 제거한 프로세스에서 Qt100/200별 생성/재실행을 검사한다. `build.json`에 검사 범위를 적으며 캘린더 집중 검사와 전체 제품 회귀를 혼동하지 않는다. 실제 업무 파일은 포함하지 않는다. 독립 출고도우미3.48·UniOCR EXE는 다시 빌드하거나 덮어쓰지 않는다.

개발 중 출력/미완료 빌드를 배포본으로 취급하지 않는다. 최종 실행 파일과 실제 결과는 [달력 구현·검증 보고](CALENDAR-0.2.21.md)에 기록한다.
