# 업무돌이 0.2.31 / 출고도우미 3.53 — 조회 조건 분리형

실제 업무 DB·원문·개인 설정을 사용하지 않는다. 출고DB7 / 업무일지DB1 / 달력DB2와 기존 모바일 모델을 유지한다.

## 관련 자동 검사

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_inquiry_workspace.py src/uni_ocr/tests/test_inquiry_ui.py src/uni_ocr/tests/test_review_workspace.py src/uni_ocr/tests/test_classification_review.py src/uni_ocr/tests/test_request_review.py src/uni_ocr/tests/test_review_toolbar_lifetime.py src/uni_ocr/tests/test_review_navigation.py src/uni_ocr/tests/test_editor_focus.py src/uni_ocr/tests/test_request_dictionary.py src/uni_ocr/tests/test_request_dates.py src/uni_ocr/tests/test_request_storage.py src/uni_ocr/tests/test_request_split.py src/uni_ocr/tests/test_preview_copy.py -q --basetemp=.local/inquiry-review-new
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_inquiry_workspace.py modules/runtime/tests/test_actual_modules.py modules/runtime/tests/test_owned_dialog_themes.py modules/runtime/tests/test_workspace_tabs.py -q --basetemp=.local/inquiry-runtime-new
.venv/Scripts/python.exe -m pytest -c modules/input/pytest.ini modules/input/tests -q --basetemp=.local/inquiry-input-new
```

시험 폴더는 새 이름으로 지정한다. 각 단언 결과와 프로세스 종료 코드를 모두 확인한다.
실제 데스크톱 캡처 검사는 offscreen에서 미실행으로 구분한다.

## 별도 폴더 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.31-inquiry-new -Modules @('menu','shipping')
```

기존 폴더는 덮어쓰지 않는다. 기존 의존성과 모델을 로컬에서 검증하고 통합판과 단독 출고판을 생성한다.

## 실제 Windows EXE 조회·OCR·검수·저장·재실행

개발 검증용 선택 진입점이다. 기본 실행이나 업무 DB 선택을 하지 않는다. 새 시험 루트를 명시하며, 백업 작업 종료를 기다린 후 확인한다. 재실행에는 앞에서 만든 합성 표식이 있어야 한다.

```powershell
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
$env:QT_SCALE_FACTOR='2'
$exe='./releases/Workdori-0.2.31-inquiry-new/업무돌이-0.2.31.exe'
$trial=Join-Path (Get-Location) '.local/inquiry-menu200-new'
& $exe --verify-inquiry-workspace $trial --review-phase create | Out-Null
& $exe --verify-inquiry-workspace $trial --review-phase reopen | Out-Null
```

100%는 배율1과 다른 시험 폴더로 실행한다. 단독판은 `출고도우미-3.53.exe`와 별도 시험 폴더를 사용한다. 각 자식 실행의 LOCALAPPDATA/APPDATA/TEMP/TMP도 시험 프로필로 지정한다. 검증용 Python 조율과 Python 미설치 클린 PC 검증을 혼동하지 않는다.

- `result.json`, `reopen-result.json`에서 `frozen`, `passed`, 각 체크, 종료 코드를 함께 확인한다.
- `constraints`는 본문 높이가 시안 참고 목표190 논리px에 못 미친 경우다. 기능 검사 통과와 별도로 남기고 목표 충족으로 보고하지 않는다.
- create는 실제 모바일 OCR·기존 자동 접수 저장·103건 페이지 조회·조건 변경·기존 컨트롤러를 통한 하단 검수 진입·미저장 입력 취소·명시 저장을 확인한다. 출고 회사와 검수 메모·수신인은 명시적 합성 선택/입력이며 OCR 자동 처리 성공으로 집계하지 않는다.
- reopen은 별도 프로세스에서 전체 레코드·원본 bytes·OCR 단어/좌표/신뢰도·최초 분류·미저장/완료 이력 보존을 대조하고 동일 하단 진입점으로 검수창을 재연다.
- 두 테마는 검수창을 만들기 전에 선택한다. 열린 창에서 테마만 바꾸고 라이트 검증으로 보고하지 않는다.

## 보존 및 범위 확인

`source.json`과 현재 런타임 소스, `build.json`과 EXE 지문, `environment.json`의 모델 지문을 대조한다. 기존 0.2.30/3.52 EXE는 보존한다. 실제 업무 자료를 열어 호환성을 추측하지 않는다.

```powershell
git -c core.whitespace=cr-at-eol diff --check
```

기존 전체 회귀를 통과했다고 보고하지 않는다. 오래된 접수일 중심 일력 기대 때문에 변경 전에도 실패한 3개 legacy 검사는 별도 보고서에 남긴다. 조회 엔진이나 날짜 정책을 이 검사에 맞춰 되돌리지 않는다.

2026-11-16 후속: 위 3건의 검사 자료·현재 UI 조작 경로 정비와 관련 28건 재검증을 완료했다. 제품/EXE 재빌드 없이 검사 파일만 변경했으므로 기존 배포 지문을 갱신하지 않는다. 추가 11개 기존 실패는 미해결로 구분한다. [후속 결과·검사 절차](CALENDAR-LEGACY-TESTS-3.53-RECHECK.md)를 참고한다.
