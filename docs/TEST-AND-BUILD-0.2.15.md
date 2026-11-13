# 업무돌이 0.2.15 — 확인창 가독성 수정 검사·빌드

기존 `.venv`와 PowerShell을 사용한다. 실제 업무 DB·개인 설정은 시험 경로로 지정하지 않는다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/journal/pytest.ini modules/journal/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests/test_journal.py -q
./scripts/build-modules.ps1 -Name Workdori-0.2.15-confirmation-ui-trial -Modules menu
./scripts/verify-journal.ps1 -Release releases/Workdori-0.2.15-confirmation-ui-trial
```

존재하는 배포 폴더는 덮어쓰지 않는다. 이번에는 업무돌이 통합 EXE만 빌드한다. 기존 단독 EXE·출고도우미 3.47·저장 형식은 유지한다.

업무일지 41검사와 조립 경계 7검사, 총 48검사를 이번 수정의 관련 범위로 실행했다. 새 확인창 검사는 다크/라이트 × 삭제/미저장 × 확인/취소의 8시나리오다. 실제 WorkdoriWindow의 테마를 상속한 화면에서 행 버튼/새 기록 버튼을 눌러 메시지 상자를 열고, 렌더링 배경·글자 대비·취소 기본 선택·데이터 결과·전역 팔레트 불변을 확인한다. Qt200%에서 같은 8시나리오를 반복하되 기능 수에 추가 합산하지 않는다.

EXE 검증기는 실제 확인창을 열어 문구가 보이는지, 글자색과 렌더링 배경이 현재 테마를 따르는지 검사하고 `confirmation-delete-dark.png`, `confirmation-discard-dark.png`, `confirmation-delete-light.png`, `confirmation-discard-light.png`를 배율별로 남긴다. 기존 생성·수정·저장·삭제·입력 보호·별도 프로세스 재실행 검사도 유지한다. 모든 작업은 시험 DB와 합성 자료로만 수행한다.

기존에 재현된 간헐 기동 중단의 원인 조사는 이번 수정에서 분리한다. 중단이 나타나면 실패 기록을 보존하고 이번 색상 수정으로 기동 문제가 해결됐다고 표시하지 않는다. 독립 라이브러리 전체 검사는 반복하지 않는다.
