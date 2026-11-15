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
