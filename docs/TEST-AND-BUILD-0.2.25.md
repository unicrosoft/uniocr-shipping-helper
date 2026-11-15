# 업무돌이0.2.25 — 통합 백업 파일 선택·검사

현재 Windows/Python3.12 x64/PySide6 환경과 기존 오프라인 모델을 사용한다. 실제 업무 DB·원문·개인 설정은 시험에 사용하지 않는다. GUI 검사는 순차 실행한다. 출고3.49 단독판을 새로 만들거나 기존 배포를 덮어쓰지 않는다.

## 자동 검사

```powershell
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
.venv/Scripts/python.exe -m pytest -c modules/backups/pytest.ini modules/backups/tests -q
```

자동 검사는 선택된 회귀 범위다. 기존 모델 파일 전체/독립 라이브러리 전체/전역 캡처 전체가 통과했다는 뜻이 아니다. 오류 주입은 시험 DB에서만 수행한다. 실제 디스크 충만이나 전원 차단을 사용하지 않는다.

## 실제 UI·복원·재실행

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new --backup-phase create
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new --backup-phase reopen
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new --backup-phase returned
```

create는 새 폴더만 사용한다. 요청서/증빙 원본·품목·수기 요청문·완료된 업무/할 일·반복 회차를 합성하고, 수동 백업→자료 변경→외부 파일 선택/재검사→명시적 복원을 수행한다. reopen은 새 프로세스에서 세 DB 전체 덤프 지문을 대조하고 복원 전 상태로 돌아간다. returned는 세 번째 프로세스에서 복귀 DB·설정을 대조한다. 지정 폴더 밖 SQLite 연결을 거부하며 시작 프로그램 설정에는 가짜 백엔드를 쓴다.

파일 선택은 검사에 한해 실제 Qt 비네이티브 파일 창을 사용하고 자동화한다. 제품의 Windows 기본 파일 창 사용 설정은 바꾸지 않는다. Windows 네이티브 파일 선택창의 자동 조작 검증과 구분한다. 검사 중단/실패 폴더를 덮어쓰지 않는다.

## 별도 배포 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.25-backup-file-selection -Modules menu
./scripts/verify-common-backup.ps1 -Release releases/Workdori-0.2.25-backup-file-selection
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.25-backup-file-selection
```

EXE 검증은 개발 Python/PATH를 제외하고 Qt100/200별로 실제 EXE를 순차 실행한다. 각 보고의 `passed/frozen/business_database_used`, 종료 코드, EXE SHA256와 현재 소스 지문을 함께 확인한다. 실제 EXE를 확인하기 전에는 배포의 `verified`를 성공으로 바꾸지 않는다. 각 검증 결과/제한은 별도 보고에 남기고 마지막 `build.json`의 검증 범위를 전체 기능 통과로 해석하지 않는다.

이번 변경은 DB7/업무일지DB1/달력DB1, 통합 ZIP 형식1, 기존 출고 ZIP 형식1, 자동 실행·보관 정책·실제 복원 엔진을 유지한다. 상세 범위와 최종 결과는 [구현 보고](COMMON-BACKUP-0.2.25.md)에 기록한다.
