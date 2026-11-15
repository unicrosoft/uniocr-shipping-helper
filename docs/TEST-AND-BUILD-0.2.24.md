# 업무돌이0.2.24 / 출고도우미3.49 — 일력·배송 확인 조회

기존 Windows Python3.12/PySide6 환경과 로컬 모델을 사용한다. 새 패키지·모델·외부 서비스를 추가하지 않는다. GUI 검사는 같은 데스크톱에서 동시에 실행하지 않는다. 실제 업무 DB·원문·개인 설정은 시험에 사용하지 않는다.

## 관련 검사

```powershell
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/input/tests src/uni_ocr/tests/test_loading_sort.py src/uni_ocr/tests/test_regional_dispatch.py src/uni_ocr/tests/test_dispatch_calendar.py src/uni_ocr/tests/test_shipping_query.py src/uni_ocr/tests/test_visit_shipping.py src/uni_ocr/tests/test_shipping_trash.py src/uni_ocr/tests/test_jl_review.py src/uni_ocr/tests/test_jl_review_ui.py src/uni_ocr/tests/test_jl_clipboard_receipt.py src/uni_ocr/tests/test_proof_queue.py src/uni_ocr/tests/test_proof_recheck.py -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q
.venv/Scripts/python.exe -m pytest -c modules/backups/pytest.ini modules/backups/tests -q
```

위 명령은 기존의 선택 검사 범위다. runtime의 실제 모델 파일 전체 검사·factory_failure를 포함한 전체 검사를 통과했다는 의미가 아니다. 독립 라이브러리 전체 검사를 반복하지 않는다.

## 명시적 소스 UI 검사

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-day-scope .local/day-scope-source-new
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-day-scope .local/day-scope-source-new --scope-phase reopen
```

create는 새 폴더만 받고 기존3열 UI 검사 뒤 승인 조회 흐름을 실제 화면에서 확인한다. reopen은 성공한 합성 create 폴더만 받아 별도 프로세스로 상태·시각·조회 순서·DB7을 대조한다. 모듈별 DB·설정·시작 프로그램 경로를 시험용으로 명시하며, 폴더 밖 SQLite 접근을 거부한다. 통과하지 않은 실행은 같은 폴더에 덮어쓰지 않는다.

## 두 배포본 별도 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.24-ready -Modules menu
./scripts/build-modules.ps1 -Name ShippingHelper-3.49-ready -Modules shipping
./scripts/verify-day-scope.ps1 -Release releases/Workdori-0.2.24-ready
./scripts/verify-day-scope.ps1 -Release releases/ShippingHelper-3.49-ready
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.24-ready
./scripts/verify-common-backup.ps1 -Release releases/Workdori-0.2.24-ready
```

이름이 존재하면 빌드는 중단한다. 기존 배포를 덮어쓰지 않는다. 각 검증기는 개발 Python/PATH를 제외한 환경에서 실제 새 EXE를 실행하고 SHA256·frozen·시험 DB 표식을 확인한다. GUI 검사는Qt100/200을 순차 실행한다. 새 조회 검사는 각 배율의 생성/업무 처리와 별도 프로세스 재열기를 포함한다.

검사별 범위와 통과/실패는 각각의 summary를 기준으로 본다. build.json의 마지막 verified는 그 검사 범위이며 전체 라이브러리·모든 OCR 양식·실업무·다른 PC 검증을 뜻하지 않는다. 제한 환경의 OLE 실패는 통과로 바꾸지 않는다. 200%의 작은 논리 화면에서는 기존 독립 업무 스크롤로 각 항목과 배송 버튼의 전체 접근성을 검증한다. 동시에 모두 보이는지는 `maximized_work.all_visible_without_scroll`에 별도 기록하며 false를 동시 표시 통과로 해석하지 않는다.

소스 지문은 각 배포의 source.json과 `scripts/module_manifest.py`로 비교한다. 시험 DB·캡처·로그·EXE·모델은 Git 업로드 대상이 아니다. 실제 결과·초기 실패·제한은 [조회 보완 보고](SHIPPING-SCOPE-0.2.24.md)에 구분한다.
