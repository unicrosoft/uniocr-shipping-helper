# 공통 백업·복원 시험·빌드

기존 Windows Python3.12 x64 가상환경과 로컬 모델을 사용한다. 새 패키지나 모델을 받지 않는다. GUI 검사는 동시에 실행하지 않는다. 모든 명령은 저장소 루트에서 실행하며 실제 업무 자료를 시험 인자로 넣지 않는다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q
.venv/Scripts/python.exe -m pytest -c modules/backups/pytest.ini modules/backups/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
```

새 엔진 검사는 형식 경계·합성 DB와 파일·시점 고정 이후 동시 수정·실패/취소/공간 부족·기존 출고 호환·복원 중 실제 시험 프로세스 종료와 다음 열기 전 복구를 포함한다. runtime의 실제 모델/클립보드 파일과 factory_failure 모델 경로는 선택 검사에서 제외한다. 전체 runtime/OCR 통과라고 보고하지 않는다.

실제 소스 GUI에서 신규 시험 폴더로 세 번 실행한다. `reopen`과 `returned`는 동일 폴더를 지정하는 **별도 프로세스**다. 시험 진입점은 SQLite 연결이 지정 폴더 밖으로 나가는 것을 감사 훅으로 거부한다.

```powershell
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new --backup-phase reopen
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-common-backup .local/common-backup-source-new --backup-phase returned
```

각 JSON의 `passed`, `errors`, 실제 수행 단언을 확인한다. 백업 생성/변경/입력 보호 거부/명시 확인/정상 종료 후 복원, 다음 프로세스의 전체 자료 대조, 복원 전 상태 선택/확인/복원, 세 번째 프로세스의 DB·설정 대조를 수행한다. GUI 캡처는 다크·라이트/좁은 창과 확인창이다. Qt200%는 별도 출력 폴더와 `QT_SCALE_FACTOR=2`로 같은 세 번 실행한다.

새 통합 EXE는 이전 배포를 덮어쓰지 않는 폴더에 만든다.

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.22-common-backup -Modules menu
./scripts/verify-common-backup.ps1 -Release releases/Workdori-0.2.22-common-backup
.venv/Scripts/python.exe scripts/verify_workdori_icon.py --release releases/Workdori-0.2.22-common-backup
```

검증 스크립트는 EXE 지문을 확인하고 개발 Python/PATH를 제외한 환경에서 Qt100/200 각각 세 프로세스를 실행한다. 일반 검사용 창은 사용자가 볼 수 있어야 하므로 해당 소유 프로세스에만 Normal 창 스타일을 사용한다. 제한 시간 초과 시 그 검사 프로세스만 종료한다. 검증 범위를 `build.json`에 기록하며 소스 지문과 비교한다. 원본 업무 DB·사용자 설정·검사 DB·로그·ZIP을 EXE 데이터에 포함하지 않는다.
