# 업무돌이0.2.17 — 업무일지 검사·빌드

기존 가상환경을 사용하며 GUI 검사는 순서대로 실행한다. 실제 업무 DB·원문·개인 설정은 사용하지 않는다. 기존 배포 폴더는 덮어쓰지 않는다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q
./scripts/build-modules.ps1 -Name Workdori-0.2.17-journal-ui-final -Modules menu
./scripts/verify-journal.ps1 -Release releases/Workdori-0.2.17-journal-ui-final
```

Qt200% 반복은 별도 프로세스에서 `QT_SCALE_FACTOR=2`를 적용하고 `test_review_layout.py`, `test_messages.py`를 실행한다. 원래 환경변수는 검사 뒤 복구한다. 캡처/키보드 검사는 데스크톱 입력이 가능한 일반 사용자 환경에서 실행하며 관리자 권한은 요구하지 않는다.

`verify-journal.ps1`은 통합 EXE만 검사한다. 매 실행마다 새 시험 폴더/합성 DB·설정을 만들고 SQLite 접근을 그 폴더로 제한한다. Qt100/200마다 생성→별도 프로세스 재실행을 순서대로 확인한다. 실제 변경 없는 출고 기록과 기존 로컬 OCR의 동작을 함께 확인하며 라이브러리 전체 검사는 반복하지 않는다.

기존 기동 수명 수정의 재발 검사는 성공한 합성 `create.json`이 있는 폴더를 `--seed`로 지정한다. 아래 예시의 시드 경로는 이전에 검증한 합성 자료이며 실제 업무 자료를 지정하면 안 된다. 출력 경로는 존재하지 않는 새 시험 폴더여야 한다.

```powershell
.venv/Scripts/python.exe scripts/verify_startup_restarts.py --release releases/Workdori-0.2.17-journal-ui-final --seed verification/journal-exe-20261113-105849-411/scale-1 --output verification/journal-017-exe-restarts --runs 10 --scales 1 2
```

이 도구는 당일 정상 백업 존재 조건으로 기동하고, 매번 결과 보고·프로세스 정상 종료·시험 DB 두 파일의 바이트 보존을 요구한다. 첫 실패에서 중단하며 실패를 통과로 대체하기 위해 반복하지 않는다. 관련 기능 수에 실행 횟수를 중복 합산하지 않는다.

빌드 소스 지문, EXE 지문, 개별 결과 경로와 미검증 환경은 [실제 적용·검증 보고](JOURNAL-UI-0.2.17-VERIFICATION.md) 및 배포의 `journal-ui-verification.json`에 기록한다. 이전0.2.16의 기동 수명 수정·출고 형식7·업무일지 형식1을 유지하며 업무일지는 여전히 출고 백업과 별도 보관한다.
