# 업무돌이 0.2.30 / 출고도우미 3.52 — 균형형 OCR 검수

기존 모바일 모델과 출고 DB7·업무일지 DB1·달력 DB2를 유지한다. 실제 업무 자료는 시험에 사용하지 않는다.
승인한 시안의 배치만 적용하며 저장·원문·사전·체크리스트 규칙은 기존 구현을 사용한다.

## 자동 검사

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_review_workspace.py src/uni_ocr/tests/test_classification_review.py src/uni_ocr/tests/test_request_review.py src/uni_ocr/tests/test_review_toolbar_lifetime.py src/uni_ocr/tests/test_review_navigation.py src/uni_ocr/tests/test_editor_focus.py src/uni_ocr/tests/test_request_dictionary.py src/uni_ocr/tests/test_request_dates.py src/uni_ocr/tests/test_request_storage.py src/uni_ocr/tests/test_request_split.py src/uni_ocr/tests/test_preview_copy.py -q --basetemp=.local/balanced-review-unit-new
.venv/Scripts/python.exe -m pytest -c modules/input/pytest.ini modules/input/tests -q --basetemp=.local/balanced-review-input-new
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_actual_modules.py modules/runtime/tests/test_owned_dialog_themes.py modules/runtime/tests/test_workspace_tabs.py -q --basetemp=.local/balanced-review-runtime-new
```

검사 결과와 프로세스 종료 코드를 함께 확인한다. 마지막 스위트의 실제 데스크톱 캡처 검사는 offscreen에서 건너뛰며 통과로 집계하지 않는다.
검사 경로를 명시해야 저장소 전체/시험 산출물까지 재귀 탐색하지 않는다.

## 별도 배포 폴더 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.30-balanced-review-new -Modules menu,shipping
```

기존 폴더가 있으면 거부한다. 의존성 38개와 기존 모델 2개 해시를 검증하고 기존 spec으로 두 EXE를 빌드한다.
단독 UniOCR 엔진·뷰포트 UI는 변경하지 않았으며 이번에 별도 OCR EXE를 새로 만들지 않는다.

## 실제 OCR·저장·별도 재실행

실제 Windows 데스크톱에서 순차 실행한다. 모든 경로는 새 시험 폴더를 사용한다.
아래 예시는 개발 검증용 진입점이다. 기본 실행이나 업무 DB 선택을 하지 않는다.
진입점이 DB 접근을 지정 시험 루트 안으로 제한하고 세 모듈·개인 설정 대신 별도 경로를 주입한다.
시작프로그램 저장소는 메모리 대역, 트레이는 비사용이며 시작 시 백업은 정상 완료를 기다린다.

```powershell
Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue
$env:QT_SCALE_FACTOR='2'
$exe='./releases/Workdori-0.2.30-balanced-review-new/업무돌이-0.2.30.exe'
$trial=Join-Path (Get-Location) '.local/balanced-review-menu200-new'
& $exe --verify-review-workspace $trial --review-phase create | Out-Null
& $exe --verify-review-workspace $trial --review-phase reopen | Out-Null
```

100%에서는 `QT_SCALE_FACTOR=1`과 새 폴더를 사용한다. 단독판은 `출고도우미-3.52.exe`와 또 다른 시험 폴더로 실행한다.
실제 실행 기록은 자식별 LOCALAPPDATA/APPDATA/TEMP/TMP를 시험 루트에 따로 두고,
EXE 자식의 PATH에서 개발 Python을 제거했다. 다른 PC·Python 미설치 클린 PC 검증을 의미하지 않는다.

`result.json`, `reopen-result.json`의 passed/각 항목/오류/frozen과 종료 코드를 함께 확인한다.
create는 실제 기존 OCR 작업자 → 검수 → 회사 수동 선택 → 사용자 수정 → 명시적 저장이다.
reopen은 **새 프로세스**에서 전체 저장값·원본 bytes·OCR 단어/좌표/신뢰도·날짜 근거를 대조한다.
합성 요청서의 품목·수량·단위와 명시된 날짜·상차시각은 수동 보정하지 않고 자동 결과를 검사한다.
회사·수신인 수정·메모는 명시적 사용자 입력이므로 자동 추출 성공에 포함하지 않는다.

기존 단축키·원문 복사는 별도 `--verify-input <새 시험 폴더>`로 같은 두 EXE/두 배율을 순차 검사한다.
이 검사는 실제 클립보드를 사용하므로 사용자가 복사해 둔 내용은 검사 실행 중 바뀔 수 있다.
업무 문서·DB·개인 설정은 사용하지 않는다.

## 지문과 보존

`build.json`의 EXE 해시와 실제 파일, `environment.json`의 모델 지문을 대조한다.
빌드 뒤 수정된 검사 파일은 보고서에 분리하고 런타임 소스 지문은 반드시 일치해야 한다.
기존 배포 EXE와 모델 해시는 실행 전후 보존한다. 실제 업무 자료를 열어 호환성을 추측하지 않는다.

```powershell
git -c core.whitespace=cr-at-eol diff --check
```
