# 업무돌이 0.2.18 — 전체 모듈 공통 UI 검사·빌드

사용자가 승인한 업무일지 시안을 홈·출고·OCR·업무일지에 적용한다. 기존 가상환경을 사용하고 GUI 검사와 EXE 검사는 순서대로 실행한다. 새 체크아웃은 Git에 포함되지 않은 고정 의존성·모델을 [DEVELOPMENT.md](DEVELOPMENT.md)와 [보존 안내](GIT-PUBLISH-0.2.18.md)에 따라 먼저 준비한다. 실제 업무 DB·원문·개인 설정을 지정하지 않는다. 새 폴더에 빌드하며 기존 단독 EXE와 배포는 보존한다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/input/pytest.ini modules/input/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/proofs/pytest.ini modules/proofs/tests -q
.venv/Scripts/python.exe -m pytest -c modules/backups/pytest.ini modules/backups/tests -q
.venv/Scripts/python.exe -m pytest -c libraries/uni-ui/pyproject.toml libraries/uni-ui/tests/test_workspace_tabs.py libraries/uni-ui/tests/test_shared.py -q
```

`test_unified_presentation.py`는 실제 조립한 네 모듈과 소유 보조 창·독립 창의 경계를 검사한다. 시험 DB와 가짜 시작프로그램 저장소만 사용한다. 새 체크 항목에는 공유 글꼴/크기·외부 창 격리·재표시 스타일 누적 방지·640px·선택 블루/증빙 노랑/전체 완료 회색의 실제 그리기가 포함된다. `QT_SCALE_FACTOR=2`의 별도 프로세스로 같은 새 검사를 반복하고 환경변수는 복구한다. 독립 OCR·데이터 라이브러리 전체 검사는 반복하지 않는다.

```powershell
$ErrorActionPreference='Stop'
$runName='Workdori-0.2.18-local-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$releasePath=Join-Path 'releases' $runName
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-workspace (Join-Path 'verification' ($runName+'-source'))
if ($LASTEXITCODE -ne 0) { throw 'Source verification failed.' }
./scripts/build-modules.ps1 -Name $runName -Modules menu
./scripts/verify-workspace.ps1 -Release $releasePath
./scripts/verify-journal.ps1 -Release $releasePath
# 바로 위 검사에서 생성한 태그 있는 합성 seed만 사용한다.
$journalRun=Get-ChildItem -LiteralPath verification -Directory -Filter 'journal-exe-*' | Sort-Object Name | Select-Object -Last 1
$seedPath=Join-Path $journalRun.FullName 'scale-1'
./scripts/verify-workflow-repairs.ps1 -Release $releasePath
```

검사기는 새 시험 폴더를 생성한다. workspace/journal은 SQLite 접근을 해당 시험 경로로 제한한다. 캡처·클립보드 검사는 데스크톱 입력이 가능한 일반 사용자 환경이 필요하다. Qt100/200은 Qt 배율 모의 환경이며 서로 다른 실제 모니터 간 이동/Windows 설정 변경까지 검증한 것으로 보고하지 않는다.

기동 수명 회귀 검사는 성공한 이전 합성 create 보고가 있는 시드를 복사해 실행한다. DB 두 파일의 바이트 보존과 정상 프로세스 종료를 매번 요구하며 실패를 통과로 바꾸기 위해 반복하지 않는다.

```powershell
.venv/Scripts/python.exe scripts/verify_startup_restarts.py --release $releasePath --seed $seedPath --output (Join-Path 'verification' ($runName+'-restarts')) --runs 10 --scales 1 2
if ($LASTEXITCODE -ne 0) { throw 'Restart verification failed.' }
```

실제 결과·실패 이력·남은 제한은 WORKSPACE-UI-0.2.18-VERIFICATION.md와 배포의 workspace-ui-verification.json에 기록한다. 출고 형식7·업무일지 형식1·백업 경계는 유지한다. 업무일지는 기존 출고 백업에 포함되지 않는다.

이 변수 예시는 같은 PowerShell 세션에서 순서대로 실행한다. 기존 개발 시각 경로를 그대로 복사하는 대신 매번 새 경로를 만든다. 과거 검증 원본·EXE·ZIP·캡처·모델은 [Git 보존 범위](GIT-PUBLISH-0.2.18.md)에 따라 업로드하지 않는다.
