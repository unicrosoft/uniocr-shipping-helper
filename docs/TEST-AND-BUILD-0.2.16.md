# 업무돌이 0.2.16 — 기동 수명 회귀·빌드·재실행 절차

기존 가상환경과 PowerShell을 사용한다. 실제 업무 DB·원문·개인 설정은 사용하지 않는다. GUI 검사는 하나씩 실행한다. 캡처·키보드·클립보드 검사는 데스크톱 입력 권한이 있는 일반 사용자 환경이 필요하며 관리자 권한은 요구하지 않는다.

```powershell
./scripts/test-backup-module.ps1
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
./scripts/build-modules.ps1 -Name Workdori-0.2.16-startup-fix -Modules menu
./scripts/verify-journal.ps1 -Release releases/Workdori-0.2.16-startup-fix
./scripts/verify-backup-flow.ps1 -Release releases/Workdori-0.2.16-startup-fix
```

기존 배포 폴더는 덮어쓰지 않는다. 이미 같은 이름이 있으면 새 이름을 사용한다. 업무돌이 통합 EXE만 빌드하며 기존 단독 EXE는 보존한다. 출고 형식7·업무일지 형식1을 변경하지 않는다.

`verify-journal.ps1`이 만든 성공한 합성 `scale-1` 폴더를 아래 `--seed`에 지정한다. 아래 경로는 이번 검사의 실제 경로다. 출력은 존재하지 않는 새 `verification` 하위 폴더여야 한다.

```powershell
.venv/Scripts/python.exe scripts/verify_startup_restarts.py --source --seed verification/journal-exe-20261113-102215-510/scale-1 --output verification/startup-fixed-source --runs 10 --scales 2 1
.venv/Scripts/python.exe scripts/verify_startup_restarts.py --release releases/Workdori-0.2.16-startup-fix --seed verification/journal-exe-20261113-102215-510/scale-1 --output verification/startup-fixed-exe --runs 10 --scales 1 2
```

재실행 도구는 해당 새 시험 경로의 정상 일일 백업을 먼저 만든다. 원래 시험 DB 두 파일은 각 실행 전후 바이트가 같아야 한다. 프로세스 종료 코드·새 결과 보고·frozen 여부를 확인하고 첫 실패에서 멈춘다. 기동 실패를 숨기기 위한 제품 자동 재시도는 없다.

새 수명 회귀 검사는 `modules/backups/tests/test_worker_lifetime.py`이다. Qt의 종료 신호 이후 내부 정리 구간을 검사에서만 늘려 관찰하며, 실제 컨트롤러 슬롯은 교체하지 않는다. 패치 이전에는 정리가 끝나기 전에 작업 객체가 GUI에서 파괴되는 실패가 보이고 이후에는 자기 스레드에서 정리된다.

빌드와 두 EXE 검사기는 각자 `build.json`의 검증 범위를 기록하므로 한 결과로 전체를 대표하지 않는다. 이번 배포의 결합 기록 `startup-verification.json`과 [실제 결과·실패·한계](STARTUP-0.2.16-VERIFICATION.md)를 함께 확인한다. 독립 라이브러리 전체 검사는 반복하지 않는다.
