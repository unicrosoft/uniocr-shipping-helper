# 업무돌이 0.2.27 — 달력 공간 개선 시험·빌드

출고도우미3.50, 출고DB7/업무일지DB1/달력DB1을 유지한다. 기존 개발Python/PySide6와 고정 의존성·오프라인 모델만 사용한다. 실제 업무 DB·원문·개인 설정은 사용하지 않는다.

검사는 새 시험 폴더와 시험 프로필에서만 실행한다. 아래 환경변수는 별도 검사 셸/자식 프로세스에만 적용한다. 이미 사용한 출력 폴더를 재사용하지 않는다.

```powershell
$qaRoot=Join-Path (Get-Location) ('.local/calendar-027-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
foreach($key in @('LOCALAPPDATA','APPDATA','TEMP','TMP')) {
    $folder=Join-Path $qaRoot $key
    New-Item -ItemType Directory -Path $folder -Force | Out-Null
    Set-Item -LiteralPath ('Env:'+$key) -Value $folder
}
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q --basetemp (Join-Path $qaRoot 'pytest100')
$env:QT_SCALE_FACTOR='2'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q --basetemp (Join-Path $qaRoot 'pytest200')
Remove-Item Env:QT_QPA_PLATFORM
./scripts/verify-calendar-layout.ps1 -Name calendar-027-new-layout-run
```

일정0/1/30건, 긴 원문, 다크/라이트, 폭1099/1100, 낮은 창과 최소 높이를 같은 엄격한 기준으로 확인한다. 공간 제약·적용 대상 아님·미실행은 통과에 합산하지 않는다. 검사기의 논리 크기 제어와 실제 물리 모니터 검증을 구분한다.

```powershell
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar (Join-Path $qaRoot 'source100') --calendar-phase create
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar (Join-Path $qaRoot 'source100') --calendar-phase reopen
$env:QT_SCALE_FACTOR='2'
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar (Join-Path $qaRoot 'source200') --calendar-phase create
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-work-calendar (Join-Path $qaRoot 'source200') --calendar-phase reopen
./scripts/build-modules.ps1 -Name Workdori-0.2.27-new-calendar-build -Modules menu
./scripts/verify-work-calendar.ps1 -Release releases/Workdori-0.2.27-new-calendar-build
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.27-new-calendar-build
```

실제 EXE 검증은 별도 프로세스에서 수행하고 기존 EXE를 덮어쓰지 않는다. `build.json`의 EXE SHA256과 `source.json`의 소스 지문, 각 검사의 `frozen`/종료 코드/`passed`/오류/Qt배율을 대조한다. 마지막 검사 스크립트가 단일 `verification_scope`를 갱신하므로 배포의 `verification-results.json`에도 각 범위를 구분해 보존한다.

낮은 창의 새 검사는 간결한 상단·안내 전문·오류 표시·실제 편집창의 미저장 입력 버리기 취소·부모 창 크기 변경 중 입력 보호·조회 중 DB 쓰기 없음을 확인한다. 일반 등록/반복 편집/삭제/회차별 완료/재실행은 기존 검사를 유지한다.

독립 라이브러리 전체 검사, 다른 PC, 실제 Windows 배율 전환/혼합 DPI, 실제 업무 데이터 장기 운용, 원고 실제 인쇄, ZIP 생성은 이번 대상이 아니다. 실제 결과·초기 실패·제한은 [적용 보고](CALENDAR-SPACE-0.2.27.md)에 남긴다.

## 후속 공유 ZIP 압축 해제·실행 검증 — 2026-11-15

위는 제품 적용 당시 절차다. 후속 ZIP 실행은 새 빌드 없이 이미 배포한 ZIP을 사용했다. 실제 수치·배율 차이·다른 PC/Python 미설치 클린 PC의 미검증은 [ZIP 실행 보고](ZIP-RUN-0.2.27-VERIFICATION.md)와 [정제 집계](qa/ZIP-RUN-0.2.27-summary.json)에 구분한다. 기록 보존 단계에서는 이 검사를 다시 실행하지 않았다.

1. ZIP의 보고된 SHA256와106개 파일 해시/CRC를 대조한다. 이름 중복·경로 이탈·링크를 거부한 뒤 매번 새 빈 시험 폴더에 전체를 푼다. 이전 시험 폴더와 실제 사용자 폴더는 재사용하지 않는다.
2. 새 압축 해제 EXE를 직접 지정하고 작업 폴더도 그 압축 해제 폴더로 둔다. 자식 프로세스의 PATH는 Windows 시스템 폴더만 남기며 Python/가상환경·외부 Qt 플러그인 경로를 제거한다.
3. 자식 프로세스별 LOCALAPPDATA·APPDATA·TEMP·TMP와 명시적 시험DB/설정 경로를 새 시험 루트 안으로 지정한다. 환경 변경은 검사 프로세스에만 적용한다. Qt100/200은 `QT_SCALE_FACTOR=1/2`로 분리하고 GUI 검사는 순차 실행한다.
4. 다음6개 프로세스를 실행하고 각각 종료0·`frozen=true`·`passed=true`·오류 없음·시험DB사용 및 모든 세부 확인 항목을 대조한다. 실행 실패/시간 초과/보고서 누락을 통과로 바꾸지 않는다.

| 배율별 순서 | EXE 인자 | 기대 확인 수 |
|---|---|---:|
| 통합 화면 | `--verify-workspace <새 루트/workspace-배율>` | 104 / 104 |
| 달력 생성 | `--verify-work-calendar <새 루트/calendar-배율> --calendar-phase create` | 237 / 235 |
| 같은 달력 새 프로세스 | `--verify-work-calendar <같은 달력 경로> --calendar-phase reopen` | 19 / 19 |

100/200의 실제 배율과 달력 측정DPR을 대조하고 다크/라이트의 작은 창 캡처가 각각640×480/1280×960인지 확인한다. 넓은 세로60:40의 적용 대상 아님과 이전 공간 제약을 통과로 포함하지 않는다. 실행 후에도 포함 파일·ZIP·원본 EXE 지문을 확인한다.

사용한 로컬 조율 도구는 `.local/verify-unpacked-workdori-027.py`다. 시험 루트 밖SQLite연결 거부·시작 프로그램 시험 대역은 기존 내장 검사기가 담당한다. 도구 자체는 개발 Python으로 실행하므로 실제 Python 미설치 PC 검증으로 보고하지 않는다. 전체 백업/복원·마감 미리보기·독립 라이브러리 전체 검사는 이6단계에 포함하지 않는다.

## 후속 — 다른 PC용 수동 점검 세트의 준비·재확인

[준비 보고](MANUAL-CHECK-0.2.27.md) · [25항목 HTML](qa/manual-check-0.2.27.html) · [정제 집계](qa/MANUAL-CHECK-0.2.27-summary.json).

이 단계는 새 빌드가 아니다. 기존 EXE SHA256 `4a17c780280975297b58f45ae106bfa13431fda5fe5f663746ef5b2f27bf68fe`를 유지한 별도 세트다. 원래 배포 ZIP도 유지한다. 위 제품 회귀·빌드 명령을 이번 기록 보존을 이유로 다시 실행하지 않는다.

### 다른 PC 사용자 순서

1. 전달한 `Workdori-0.2.27-manual-check-kit-20261115-185617-549553.zip` 전체를 새 짧은 로컬 경로에 푼다. 기존 업무 폴더에는 풀지 않는다.
2. 점검표 환경란에 PC 별칭·Windows·Python 설치 여부·현재 배율/해상도를 기록한다. Python을 설치/삭제하거나 Windows 보안·배율을 바꾸지 않는다. 모르는 값은 미확인으로 남긴다.
3. EXE 직접 실행 대신 `시험용으로 실행.cmd`를 쓴다. 출고·일지·달력 DB와 설정이 세트의 시험저장소를 사용한다. 설정/시작 프로그램/단축키를 변경하지 않는다.
4. OCR은 시험자료만 연다. 출고는 전체 출고에서2026-11-20을 확인하고 달력/일지는 점검표 날짜로 이동한다. 원문 TXT와 OCR 후보를 직접 대조하고 수동 보정은 그대로 기록한다.
5. 명시적으로 저장한 시험 입력만 저장한 뒤 창 닫기로 종료하고 같은 실행기로 재실행한다. 동일 시험 폴더를 다시 쓰며 DB를 초기화하지 않는다.
6. 확인한 결과만 상태를 바꾸고 TXT로 저장한 실제 파일을 확인한다. HTML이 열리지 않으면 인쇄용 TXT로 기록한다. 오류/공간 제약/미실행을 통과로 바꾸지 않는다. 실제 업무 자료를 결과에 넣지 않는다.

### 기록을 대조하는 절차

- ZIP SHA256와119개 파일/CRC를 확인하고, 포함 `SHA256SUMS.txt`의 각 파일 지문을 대조한다. 경로 이탈·중복 이름·링크와 시험저장소/실행 프로필 혼입을 거부한다.
- 원래 배포 ZIP/EXE 지문도 확인한다. 새 제품 빌드나 배포본 덮어쓰기를 하지 않는다.
- Git의 공유 HTML은 ZIP의 점검표와 SHA256 `f065cd5c25e376c6efb1b3501d4719e0d6d8762daaddee010baf0088ba1f5786`로 대조한다.
- 준비 단계의 로컬 도구는 `.local/build-manual-kit-027.py`, `.local/manual-kit-content-027.py`, `.local/package-manual-kit-027.py`, `.local/test-manual-checklist-027.cjs`다. 개인 경로와 초기 생성에 의존하는 일회성 도구이므로 Git에 올리지 않으며 그대로 재실행해 기존 시험 폴더를 수정하지 않는다.
- 초기 로직 검사는 HTML script를 Node `vm`과 DOM 대역으로 실행해25개 미실행·건수·미저장 알림·Blob TXT 내용을 검사했다. 실제 브라우저의 렌더링/다운로드와 동일한 검사가 아니다.
- 기록 보존 단계에서는 세트 CRC/지문·HTML 일치·정제 JSON·로컬 기록을 대조한다. DB 열기·GUI 검사·제품 회귀 재실행은 하지 않는다. 로컬 원본 로그/사용자 경로/결과 파일은 업로드하지 않는다.

**다른 물리 PC·Python 미설치 클린 PC의 실제 결과는 사용자의 별도 실행 전까지 미검증이다.** 이번 세트의25개 GUI 흐름 전체 및 실제 브라우저 파일 저장도 미검증이다. 기존 Qt100/200 기록·공간 제약과 이번 준비 로직 검사 수를 합산하지 않는다.
