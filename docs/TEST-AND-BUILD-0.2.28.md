# 업무돌이 0.2.28 — 일정 색상 시험·빌드 절차

출고도우미3.50/출고DB7/업무일지DB1을 유지하고 달력만DB2로 전환한다. 실제 업무 DB·원문·개인 설정을 시험에 사용하지 않는다. 아래 명령은 프로젝트 루트의 기존 개발 환경에서 실행하며 출력 경로는 매번 새 시험 폴더로 지정한다.

## 자동 검사

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q --basetemp .local/calendar-028-new100
$env:QT_SCALE_FACTOR='2'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q --basetemp .local/calendar-028-new200
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q --basetemp .local/common-backup-028-new
```

달력116항목/배율, 통합 백업41항목을 확인했다. 기존 반복·완료·삭제·보존·날짜/선택/스크롤·UI 검사를 유지하고 색상/마이그레이션/실패/중단 복구 검사를 추가했다. 같은 기능의 배율별 반복은 독립 기능 수로 합산하지 않는다. 통합 백업의 중복 ZIP 항목 거부 시험은 의도적으로 중복 이름 경고1개를 발생시킨다.

- 새 일정 기본 파랑,7개 허용 색상, 잘못된 키 거부·쓰기 없음.
- 실제 편집창 선택/미리보기·색상만 수정 시 dirty·닫기 취소/저장 실패 입력 보존.
- 11월까지 노랑/12월부터 파랑, 기준일/주기·과거 완료 시각/스냅샷/변경 이력 보존, 닫고 재열기.
- 실제 형식1 스키마의 백업·무결성/지문·형식2 전환·중복 전환 방지.
- 백업 실패 시 전환 없음, DDL 후 실패 시 롤백, 별도 프로세스 강제 중단 후 SQLite 복구, 백업 중 다른 쓰기 거부.
- 형식1 통합 백업의 읽기 전용 검사·원본 비수정·복원 후 전환, 형식2 색상/완료 복원, 중간 오류 시 전체 모듈 원복.
- 별도 합성 WAL 시험에서 메인 파일에 아직 체크포인트되지 않은 커밋 내용까지 전환 전 백업에 포함됨을 확인했다. 원본 경로·보관본은 `.local/calendar028-wal-check`이며 Git에 넣지 않는다.

전체 runtime 검사는 다음과 같이 실행했다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q --basetemp .local/runtime-028-new
```

**79통과/4실패**다. 출고 체크리스트 상태1개·기존 증빙 경고색 기대값2개는 별도 시험 폴더에 추출한 수정 전 `0ee03b5` 소스에서도 동일하게 실패했다(그 비교 범위3실패/4통과/27선택 제외). 캡처1개는 offscreen QScreen의 네이티브 모니터 해석 실패다. 이4개를 건너뛰어 전체 통과로 바꾸거나 출고/캡처/경고색 제품 로직을 수정하지 않았다. 독립 라이브러리 전체 검사는 반복하지 않았다.

## 별도 EXE 빌드

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.28-calendar-colors-new -Modules menu
```

고정 의존성/기존 모델 해시 확인 후 기존 PyInstaller spec으로 통합 EXE만 새 폴더에 빌드한다. 새 제품명은 `업무돌이-0.2.28.exe`다. 기존0.2.27 EXE/ZIP과 단독 출고도우미/UniOCR 배포본은 덮어쓰지 않는다. 빌드 성공만으로 검증 완료로 표시하지 않는다.

## 실제 EXE·재실행·복원

실행 전 별도 시험 셸/자식 프로세스에만 LOCALAPPDATA·APPDATA·TEMP·TMP를 새 `.local` 시험 프로필로 지정한다. 실제 Windows GUI 검사는 순차 실행한다. 검증기는 시험 루트 밖 SQLite 연결을 거부하고 실제 시작 프로그램 대신 시험 대역을 사용한다.

```powershell
./scripts/verify-work-calendar.ps1 -Release releases/Workdori-0.2.28-calendar-colors-new
./scripts/verify-common-backup.ps1 -Release releases/Workdori-0.2.28-calendar-colors-new
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.28-calendar-colors-new
```

각 보고서의 종료 코드·passed·frozen·오류·세부 항목·배율을 대조한다. 달력 검사는 형식1 합성 자료로 시작하며 기존 저장 계층의 실제 전환과 폼 색상 저장/선택 회차 이후 수정·새 프로세스 재실행을 포함한다. 같은 EXE 내부에서 형식1/2 통합 백업의 실제 생성·복원·내용 대조도 수행한다. 기존 통합 백업 GUI 검사는 증빙/원문/수기 요청문·세 모듈·설정·미저장 보호·명시적 승인·복원·재실행·복원 전 상태 복귀를 유지한다.

배율별 월력의 적용 대상 아님/공간 제약은 별도로 유지한다. Qt200%의 좁은 논리 화면에서 넓은 세로60:40 검사가 적용되지 않는 것을 통과로 바꾸지 않는다. 개별 스크립트가 마지막 verification_scope를 갱신하므로 최종 배포의 `verification-results.json`에서 세 범위를 함께 보존한다. source.json 지문과 현재 소스, build.json EXE 지문을 마지막으로 확인한다.

다른 PC·Python 미설치 클린 PC·실제 Windows 배율 전환·혼합DPI·다중 모니터·실제 업무 자료/대용량/장기 운용은 별도 미검증이다. 실제 EXE 결과와 화면은 [적용 보고](CALENDAR-COLORS-0.2.28.md)에 구분한다.

## 후속: runtime4실패 조사 및 실행 환경 분리

위79통과/4실패는 색상 적용 당시의 기록이다. 이후 제품 변경 없이 시험 자료와 렌더링 좌표를 보완한 전체runtime은83통과/1미실행이며, 미실행 캡처는 실제Windows Qt100/200에서 각각1통과/미실행0으로 별도 확인했다. 실제 모니터가 없는 offscreen에서 네이티브 캡처를 통과로 처리하지 않는다.

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests -q -rs --basetemp .local/runtime-followup-new
./scripts/test-native-capture.ps1
```

네이티브 실행기는 시험 전용 경로·Windows Qt·Qt100/200을 사용하며 실패/오류/미실행이면 실패한다. 플랫폼과 실제DPR을 함께 기록한다. 화면이 열린 데스크톱에서 순차 실행하며 마우스·클립보드를 사용한다. Windows 보안이나 사용자 표시 설정은 변경하지 않는다.

추가 백업 시험에서 일회성 폴더 이름 변경 거부가 관측돼 첫 실패와 재실행 결과, 복원 전 상태 보존 대조를 별도로 남겼다. 원인 해결로 처리하지 않는다. 이번 변경은 검사기와 문서뿐이므로 제품384개 소스 지문 및EXE는 기존0.2.28과 동일하며 새 빌드는 하지 않았다. 기존source.json을 재작성하지 않았고 전체539개 중 달라진 검사4개도 구분했다.

[후속 원인·전체 결과·남은 위험](RUNTIME-REGRESSION-0.2.28-FOLLOWUP.md) · [정제 QA](qa/RUNTIME-REGRESSION-0.2.28-summary.json).

## 후속: 복원 접근 거부 재현 및 실제 EXE 재검증

```powershell
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests/test_restore_access.py -q --basetemp .local/restore-access-new
.venv/Scripts/python.exe -m pytest -c modules/common-backup/pytest.ini modules/common-backup/tests -q --basetemp .local/common-backup-access-new
```

Windows에서 시험이 만든 프로세스·시험 폴더만 사용한다. 새7개는 실제 열린 파일/디렉터리에 의한 WinError5/32를 구분하며, Windows가 아니면 미실행이다. 권한·보안 설정 변경이나 제품 재시도는 없다. 최종 전체48통과/미실행0, 별도 임시 경로7통과이고, 기존 두 검사를 새 경로10회 반복해 자연 재현 여부도 구분했다.

기존0.2.28 EXE의 `--verify-common-backup` 진입점으로 Qt100/200 생성·복원/재실행/복원 전 상태 복귀6개 프로세스를 확인했다. 로컬 `.local/verify-restore-access-exe.ps1`은 시험 프로필과새verification폴더만 만들며 기존배포 build.json은 갱신하지 않는다. 제품384개 지문과EXE는 동일해 재빌드하지 않았다. 이 단계에서는 오류 주입이 소스 수준이고 EXE는 정상 업무 흐름 검사라는 범위를 유지한다.

[재현 조건·실제 결과·미확정 원인](RESTORE-ACCESS-0.2.28.md) · [정제 QA](qa/RESTORE-ACCESS-0.2.28-summary.json).

## 후속: 다른 PC용 ZIP 압축 해제·실행 검증

기존ZIP의SHA256·106개 파일 목록/CRC·파일별SHA256을 확인하고 새 빈 폴더에 경로 이탈·중복 이름·링크를 거부해 압축 해제한다. 그 폴더의EXE로 기존 `--verify-workspace` 및 `--verify-work-calendar` 생성/재실행 진입점을 사용한다. 새 빌드를 사용하거나 ZIP을 덮어쓰지 않는다.

자식EXE의 PATH를Windows시스템폴더만 남기고 PYTHON계열·가상환경·외부Qt경로를 제거한다. LOCALAPPDATA·APPDATA·TEMP·TMP와 세DB/설정을 모두 새 시험 폴더로 지정한다. 기존검사기는 시험루트 밖 SQLite접속과 실제 시작프로그램 등록을 거부한다. Qt100/200의각 workspace·calendar-create·calendar-reopen6단계는 순차 실행하고 종료0/frozen/오류/개별검사/DPR를 대조한다. 작은화면640×480/1280×960과 최종ZIP/EXE·포함106개 파일 지문도 확인한다.

이번 결과는 통합104/104·색상달력253/251·재실행19/19통과이며 초기제한실행의원문복사2실패와그시도의나머지5단계미실행도보존한다. 일반데스크톱에서같은기준으로재실행했으며시험기준이나제품을수정하지않았다. 달력200%의 적용대상아님과이전공간제약은계속별도보고한다.

로컬조율기는 `.local/verify-unpacked-workdori-028.py`, 원본위치는 [실행 보고](ZIP-RUN-0.2.28-VERIFICATION.md)에 기록했다. 조율기에개발Python을사용한것과제품이내장런타임으로실행된것을구분한다. 실제다른물리PC·Python미설치클린PC·Windows자체배율전환/혼합DPI는미검증이다. 원본로그/시험DB/EXE/ZIP은공유집계에포함하지않는다.

## 후속: 다른 PC용 수동 점검 세트

기존 검증 EXE를 재빌드하지 않고 합성 자료·전용 실행기·28항목 점검표를 별도 ZIP에 묶었다. 사용자는 개발 Python/Node를 설치할 필요가 없다. 준비 도구는 제작 PC의 개발 환경을 사용했으며,다른 물리PC·실제Python미설치클린PC의 검증으로 간주하지 않는다.

사용자는 새 로컬 폴더에 세트 전체를 풀고 `먼저 읽기.txt` → `점검표.html` → **`시험용으로 실행.cmd`** 순서로 연다. EXE를 직접 실행하지 않는다. 전용 실행기가 세DB·설정·프로필/임시경로를 시험저장소로 지정하고,처음에만 검증된 합성DB를 복사하며 재실행 시 덮어쓰지 않는다. 파일 선택기는 시험자료만 사용한다. Windows 보안/회사 정책이 막으면 우회하지 않고 기록한다.

Python 설치 여부·Windows·현재 배율/해상도를 기록하고 실제 확인한 항목만 미실행에서 변경한다. 기본파랑·새 분홍 일정 저장,12월 회차부터 파랑 변경 후11월 노랑완료 유지,앱 종료/동일 실행기 재실행을 확인한다. 결과TXT 다운로드 후 실제 파일 생성을 확인하고 합성 오류 화면과 함께 전달한다. DB·프로필·실제 문서는 보내지 않는다.

준비 결과 보존 시 ZIP CRC/119개 파일 지문·포함HTML과 공유HTML 일치를 읽기 전용 대조한다. DB를 다시 열거나 제품/GUI 검사를 반복하지 않는다. Node DOM대역의 TXT 생성 검사와 브라우저 실제 표시/다운로드 미검증,API 표식 보존과 GUI 직접 입력 미검증,마우스 geometry 오류로 인한 전체28개 흐름 미검증을 구분한다. 같은 기능을 반복한 결과를 독립 기능 수로 합산하지 않는다.

[준비 보고·로컬 도구·보호 경계](MANUAL-CHECK-0.2.28.md) · [공유용 점검표](qa/manual-check-0.2.28.html) · [정제 집계](qa/MANUAL-CHECK-0.2.28-summary.json). 실제/합성DB·이미지/PDF·원문TXT·프로필·원본로그·EXE·ZIP·모델은 Git에서 제외한다.
