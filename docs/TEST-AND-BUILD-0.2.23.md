# 업무돌이 0.2.23 — 달력 3차 UI 시험·빌드

Windows의 기존 Python 3.12/PySide6 환경과 로컬 모델을 사용한다. 새 패키지·모델을 내려받지 않는다. GUI 검사는 동시에 실행하지 않는다. 실제 업무 DB·원문·개인 설정을 시험 인자로 넣지 않는다.

## 자동 검사

저장소 루트에서 실행한다. pytest의 임시 DB는 합성 자료만 담는다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q
.venv/Scripts/python.exe -m pytest -c modules/backups/pytest.ini modules/backups/tests -q
```

runtime 명령은 기존 선택 검사 범위다. 실제 모델/네이티브 입력 파일과 `factory_failure` 경로를 포함한 전체 runtime 통과로 보고하지 않는다. 실제 OCR·PDF·원문 복사·출고 화면 연결은 아래 통합 EXE 작업공간 검사로 별도 확인한다. 독립 라이브러리 전체 검사를 반복하지 않는다.

## 실제 소스 UI·별도 프로세스 재열기

`create`는 새 폴더만 받는다. `reopen`은 **같은 합성 폴더**를 다른 프로세스에서 연다. 실제 사용자 DB 경로는 기본값으로 사용하지 않는다. QA 감사 훅은 지정 폴더 밖 SQLite 연결을 거부하며, 시작 프로그램과 개인 설정은 시험용 구현/파일로 대체한다.

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-new
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar .local/calendar-source-new --calendar-phase reopen
```

Qt200%는 별도 새 폴더와 `$env:QT_SCALE_FACTOR='2'`로 실행한다. 소스 실험에서 결과가 나오지 않으면 통과로 표시하지 않으며, 생성 프로세스를 추적하고 제한 시간과 진단 로그가 있는 독립 실행으로 확인한다. 현재 데이터와 시험 자료를 섞지 않는다.

## 통합 EXE

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.23-calendar-ui -Modules menu
./scripts/verify-work-calendar.ps1 -Release releases/Workdori-0.2.23-calendar-ui
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.23-calendar-ui
./scripts/verify-common-backup.ps1 -Release releases/Workdori-0.2.23-calendar-ui
```

빌더는 같은 폴더가 있으면 중단한다. 재빌드할 때 이전 검증 배포를 덮어쓰지 말고 새 이름을 사용한다. 첫 명령 결과는 검증 전이며 뒤 검사 결과를 확인한 후 배포한다.

검증기는 개발 Python/PATH를 제외한 환경에서 실제 새 EXE를 실행한다. 각 검사는 Qt100/200을 별도 프로세스로 실행하며, 달력은 create/reopen 두 단계, 공통 백업은 create/reopen/returned 세 단계다. 사용자가 보아야 하는 소유 UI 검사만 Normal 창 스타일을 사용하며, 제한 시간 초과 시 검사기가 직접 만든 프로세스만 종료한다.

달력 검사는 기존 등록·수정·삭제·반복·입력 보호 검사에 다음을 추가한다.

- 실제 체크박스 저장/해제와 재실행 시 상태·완료 시각 대조.
- 목록 선택과 체크 분리, 같은 날짜 스크롤 유지, 날짜 변경 초기화.
- 과거 완료 회차를 가진 반복 일정의 실제 폼 수정·확인 삭제 및 과거 이력 보존.
- 0건·1건·24건 이상, 긴 제목/원문, 월력 60:40, 주력 접힘/펼침과 7열 폭 보존, 일력 2줄/전체 상세.
- 1920×1080 및 640×480 논리 크기, 다크·라이트, Qt100/200, 고정 버튼과 배경색 검사.
- 출고 DB7·업무일지 DB1·달력 DB1 및 다른 모듈의 합성 데이터 불변.

증빙·일지·달력·출고·설정의 공통 백업 호환과 실제 새 프로세스 복원도 기존 검증기를 재사용한다. 전역 캡처 드래그·Windows 자체 DPI 설정 변경·혼합 물리 DPI·실제 업무 DB에 대한 통과를 추정하지 않는다.

`build.json`의 마지막 `verification_run`은 마지막 검사의 경로다. 여러 검사를 수행한 경우 각각의 summary와 캡처 경로를 별도 완료 보고서에 남긴다. 소스 지문은 `source.json`과 현재 `scripts/module_manifest.py` 결과로 대조한다. 업무 DB·원문·사용자 설정·시험 DB·캡처·ZIP은 EXE 데이터에 넣지 않는다.

검사 종료는 기존 백업 시점 고정 보호 구간이 끝난 뒤 정상 종료 요청을 사용한다. 보호 구간 제한 시간을 넘으면 실패로 기록하며 제품의 종료 보호를 우회해 성공시키지 않는다. Qt 캡처의 픽셀 검사는 이미지의 실제 배율을 적용한다.

작업공간 검사는 현재5탭과 명시한 시험 달력 DB를 사용한다. 원문 복사는 복사 결과 신호와 실제 Windows 클립보드 본문을 각각 검증한다. 클립보드 두 검사가 실패해도 다른 모듈의 검사 결과를 수집하지만, 실패 단언과 오류를 남기고 **전체 결과는 실패·종료 코드1**을 유지한다. Windows OLE 접근 거부 같은 환경 오류를 앱 수정이나 메모리 클립보드로 우회하지 않는다. 전체 통과가 아니면 `verify-workspace.ps1`은 실패하며 배포본을 작업공간 전체 통과로 표시하지 않는다.

## OLE 환경 비교 재현 · 후속 기록

DB·설정·모델 없이 같은 Qt 코드를 새 프로세스6개로 실행한다. 다른 GUI/클립보드 검사와 **동시에 실행하지 않는다**. 클립보드에는 시험 문자열만 쓰며 이전 사용자 클립보드를 파일로 보관하지 않는다.

```powershell
.venv/Scripts/python.exe scripts/verify_clipboard_ole.py --output verification/clipboard-ole-new
```

출력 폴더는 새 `.local/` 또는 `verification/` 하위여야 한다. 덮어쓰기·DB·네트워크 접근은 거부한다. 창 미표시/이벤트만 처리/핸들만 생성/표시/표시 후 이벤트/표시 후 숨김을 비교하며, 일반 텍스트와 보호 MIME의 실제 붙여넣기·보호 형식을 검사한다. 일반 사용자 터미널과 제한된 검사 실행에서 같은 명령을 각각 별도 새 폴더로 실행한다. 도구는 권한을 올리거나 보안 설정을 바꾸지 않으며 관리자 실행이 필요하다는 의미가 아니다.

이번 PC의 직렬 비교에서 제한 실행은 숨김3조건 실패(0x80070005), 나머지3조건 통과로 **종료 코드1**이었다. 일반 사용자 실행은6조건 통과·종료 코드0이었다. 예상된 환경 실패도 통과로 바꾸지 않는다. 최초 실패 순간의 전경 창 상태나 특정 Windows 보안 정책까지 사후 확정하지 않는다.

기존 단위/부분 복사 검사는 다음 선택 범위로 재현한다. 라이브러리 전체 검사를 뜻하지 않는다.

```powershell
.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests/test_clipboard.py -q
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_preview_copy.py src/uni_ocr/tests/test_app.py::test_real_window_flow src/uni_ocr/tests/test_app.py::test_clipboard_retry_and_new_copy_wins src/uni_ocr/tests/test_app.py::test_clear_clipboard_cancels_pending_retry -q
```

위 경로와 검사 범위는 현재 소스에 따른다. 상세 결과는 [OLE 조사 보고](CLIPBOARD-OLE-0.2.23-INVESTIGATION.md)와 [공유 집계](qa/OLE-0.2.23-summary.json)를 참고한다. 최초 EXE 회귀의 각100통과/2실패는 보존하며 후속 동일 EXE 검사는 Qt100/200 각103통과·종료 코드0이었다. 과거 배포 메타데이터를 통과로 덮어쓰지 않는다.

Git 보존 단계에서 공유용 QA 검사기1개만 추가되어 manifest는509개다. 기존 EXE 빌드 대상508개는 동일하며 해당 `source.json`을 변경하지 않는다. 업로드 제외와 재현 전제는 [Git 보존 안내](GIT-PUBLISH-0.2.23.md)를 따른다.
