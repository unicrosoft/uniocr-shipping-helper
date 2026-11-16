# 업무돌이 0.2.32 / 출고도우미 3.54 — 시험과 빌드

실제 업무 자료를 사용하지 않는다. 매 실행에 별도 시험 DB·설정·프로필을 지정한다. 출고DB7·업무일지DB1·달력DB2 및 기존 두 OCR 모델을 유지한다.

## 관련 자동 검사

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_destination_picker.py src/uni_ocr/tests/test_request_review.py src/uni_ocr/tests/test_review_workspace.py src/uni_ocr/tests/test_review_navigation.py src/uni_ocr/tests/test_request_storage.py src/uni_ocr/tests/test_destination_suggestions.py src/uni_ocr/tests/test_request_split.py src/uni_ocr/tests/test_review_toolbar_lifetime.py src/uni_ocr/tests/test_classification_review.py -q --basetemp=.local/destination-regression-new
```

200%에서는 배율을2로 바꾸고 `test_destination_picker.py`, `test_review_workspace.py`, `test_review_navigation.py`를 다른 basetemp로 실행한다. 실제 모듈 회귀는 `modules/runtime/pytest.ini`를 사용해 `test_actual_modules.py`, `test_owned_dialog_themes.py`, `test_workspace_tabs.py`, `test_inquiry_workspace.py`를 실행한다. 검사 개수·배율·재실행 단언 수를 서로 다른 기능 개수로 합산하지 않는다. 프로세스 종료 코드도 함께 확인한다.

검사 종료 도우미는 단언이 끝난 뒤 자신이 만든 합성 클립보드 자료를 QApplication이 살아 있을 때 정리한다. 제품의 원문 복사와 보호 MIME 검증은 유지한다. 저장·복원 검사에서 간헐적인 파일 교체 접근 거부가 발생하면 실패 실행을 보존하고 원인 미확정과 별도 재검사 결과를 구분한다. 재시도 성공만으로 원인 해결이라 표시하지 않는다.

## 새 폴더 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.32-destination-new -Modules @('menu','shipping')
```

기존 폴더는 덮어쓰지 않는다. 설치된 로컬 의존성과 모델을 확인한 뒤 통합판과 단독 출고판을 생성한다. 빌드 완료는 실행 검증 완료와 다르다.

## 실제 EXE 저장·재실행

아래는 개발 검증 진입점이며 일반 사용자 실행 절차가 아니다. LOCALAPPDATA/APPDATA/TEMP/TMP도 새 시험 프로필로 지정한다. 기본 업무 DB 선택이나 실제 사용자 설정을 사용하지 않는다.

```powershell
$env:QT_QPA_PLATFORM='windows'
$env:QT_SCALE_FACTOR='1'
$exe='./releases/Workdori-0.2.32-destination-new/업무돌이-0.2.32.exe'
$trial=Join-Path (Get-Location) '.local/destination-menu100-new'
& $exe --verify-destination-picker $trial --review-phase create | Out-Null
& $exe --verify-destination-picker $trial --review-phase reopen | Out-Null
```

100%·200%와 두 EXE는 별도 루트로 수행한다. create는 기존 모바일 OCR로 합성 요청서를 읽고, 기존 자동 접수·현재 출고 검수·원문 선택·명시 보정·하차지 적용·최종 저장을 확인한다. reopen은 별도 프로세스에서 출고 전체값·원본 bytes·OCR 좌표/신뢰도·선택 근거·보정값·다른 출고 보존을 대조한다. `result.json`, `reopen-result.json`, `frozen`, 종료 코드, Windows fatal 진단을 함께 확인한다.

`--verify-module`은 기존 네 모듈 주요 기동 회귀에 사용한다. 실제 배포의 `build.json`, EXE SHA256, `source.json`, 환경 모델 지문을 확인한다. 다른 PC/Python 미설치 PC에서 확인했다고 간주하지 않는다.

## 업무일지 자동검사 후속 보완

[조사 보고서](JOURNAL-QA-0.2.32-INVESTIGATION.md)의수정은검증전용코드다. 일반업무로직/DB형식은변경하지않는다. 예외시현재스레드진단과정상지점전체스레드체크포인트를유지하며,RPC코드를필터하지않는다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_probe_exit.py src/uni_ocr/tests/test_input_probe_ready.py -q --basetemp=.local/journal-unit-new
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_journal.py modules/runtime/tests/test_calendar.py modules/runtime/tests/test_common_backup.py -q --basetemp=.local/journal-runtime-new
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q --basetemp=.local/journal-module-new
./scripts/build-modules.ps1 -Name Workdori-0.2.32-journal-qa-new -Modules @('menu')
./scripts/verify-journal.ps1 -Release ./releases/Workdori-0.2.32-journal-qa-new
```

통합EXE전용검사기는Qt100/200작성/재실행별프로필·DB경로를분리하고프로세스종료후native로그도읽는다. `passed`는기능단언/종료범위이며 `native_diagnostics_clean`과진단문구를함께확인한다. 해당값이false면Windows진단이사라졌다고보고하지않는다. 의도적실패대조는실패/종료1로남겨야하며자동통과로합산하지않는다. 실제물리혼합DPI/IME/다른PC검증과구분한다.
