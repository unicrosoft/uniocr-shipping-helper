# 업무돌이0.2.26 / 출고도우미3.50 — 시험·빌드

Windows/Python3.12 x64와 기존 고정 의존성·오프라인 모델을 사용한다. 실제 업무DB·원문·개인 설정은 사용하지 않는다. GUI 검사는 겹치지 않게 순차 실행한다.

```powershell
.venv/Scripts/python.exe -m pytest -c modules/closing/pytest.ini modules/closing/tests -q
.venv/Scripts/python.exe -m pytest -c modules/dashboard/pytest.ini modules/dashboard/tests -q
.venv/Scripts/python.exe -m pytest -c modules/runtime/pytest.ini modules/runtime/tests --ignore=modules/runtime/tests/test_actual_modules.py -k 'not factory_failure' -q
.venv/Scripts/python.exe -m pytest src/uni_ocr/tests/test_shipping_query.py src/uni_ocr/tests/test_jl_dispatch.py src/uni_ocr/tests/test_jl_review.py src/uni_ocr/tests/test_proof_storage.py src/uni_ocr/tests/test_proof_recheck.py src/uni_ocr/tests/test_proof_queue.py -q
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-closing .local/new-closing-source --closing-phase create
.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py --verify-closing .local/new-closing-source --closing-phase reopen
```

source create는 새 빈 폴더만 사용한다. reopen은 같은 모듈·시험 경로에서 새 프로세스로 실행한다. source shipping 검사는 `shipping_entry.py`를 사용한다. `QT_SCALE_FACTOR=1`과2는 별도 시험 경로로 실행한다. 검사기는 명시한 시험 루트 밖SQLite연결을 거부하고 시작 프로그램 설정은 시험 대역으로 처리한다. Windows 접근 제한으로 재검증이 필요하더라도 제품 보안 설정·클립보드 보호를 해제하지 않는다.

```powershell
./scripts/build-modules.ps1 -Name Workdori-0.2.26-closing-preview -Modules menu
./scripts/build-modules.ps1 -Name ShippingHelper-3.50-closing-preview -Modules shipping
./scripts/verify-closing.ps1 -Release releases/Workdori-0.2.26-closing-preview
./scripts/verify-closing.ps1 -Release releases/ShippingHelper-3.50-closing-preview
./scripts/verify-workspace.ps1 -Release releases/Workdori-0.2.26-closing-preview
```

빌드 대상 이름이 이미 있으면 새 이름으로 실행하며 이전 배포를 덮어쓰지 않는다. 실제EXE검사는 개발Python/PATH없이Qt100/200·다크/라이트·640px/넓은 창과 독립 프로세스 재실행을 확인한다. EXE해시와 현재 빌드 소스를 함께 대조한다. 전체 독립 라이브러리 검사를 반복했다는 의미가 아니다. 실제 인쇄·파일 내보내기·회사 양식 검증은 이번 기능에 포함하지 않는다.

최종 결과와 초기 실패·미검증 범위는 [구현·검증 보고](CLOSING-PREVIEW-0.2.26.md), 공유 가능한 집계는 [합성 QA 요약](qa/CLOSING-0.2.26-summary.json)에 남긴다. 마지막 검사 스크립트가 `build.json`의 단일 범위를 갱신하므로 배포의 `verification-results.json`에서도 조회 검사와 기존 통합 검사를 각각 확인한다. 수정하지 않은 독립 라이브러리 전체 검사나 runtime 제외 사례까지 통과했다고 해석하지 않는다.

## 공유 ZIP 압축 해제 실행 — 2026-11-15 추가 기록

실제 결과와 제한은 [ZIP 실행 보고](ZIP-RUN-0.2.26-VERIFICATION.md)와 [정제 집계](qa/ZIP-RUN-0.2.26-summary.json)에 보존한다. 이번 보존 단계에서 검사나 빌드를 다시 실행하지 않았다.

재현 시에는 현재 배포 ZIP/EXE의 보고된SHA256를 먼저 대조하고, 매번 새 시험 폴더에 전체 압축을 푼다. 경로 이탈·링크·중복 이름을 거부하고 CRC와 포함106개 파일 해시를 확인한다. EXE의 작업 폴더는 그 압축 해제 폴더로 지정한다. 기존 사용자 자료 폴더를 사용하지 않는다.

자식 EXE의PATH는 Windows 시스템 폴더만 남기고 Python 관련 환경변수·VIRTUAL_ENV·외부 Qt플러그인 경로를 제거한다. LOCALAPPDATA·APPDATA·TEMP·TMP는 새 시험 폴더 안으로 지정하고 `QT_SCALE_FACTOR=1`로 실행한다. 환경 변경은 시험 자식 프로세스에만 적용한다. 각 아래 진입점에 별도의 새 시험 경로를 전달한다.

| 순서 | EXE 진입점 | 후속 단계 |
| --- | --- | --- |
| 1 | `--verify-workspace <새 시험 루트/workspace>` | 통합 화면·OCR·출고·입력 보호 |
| 2 | `--verify-work-calendar <새 시험 루트/calendar> --calendar-phase create` | 같은 시험 경로에서 새 프로세스로 `--calendar-phase reopen` |
| 3 | `--verify-common-backup <새 시험 루트/common-backup> --backup-phase create` | 같은 시험 경로에서 새 프로세스로 `--backup-phase reopen`, 이어서 `returned` |
| 4 | `--verify-closing <새 시험 루트/closing> --closing-phase create` | 같은 시험 경로에서 새 프로세스로 `--closing-phase reopen` |

합계8프로세스를 순차 실행하고 각각 종료0·실제EXE(`frozen`)·통과·실업무DB미사용·오류 없음과 단계별 기대 확인 수를 대조한다. 저장 자료·DB지문·모듈 상태는 기존 각 검사기에서 대조한다. 검사에는 시험 루트 밖SQLite연결 거부와 시작 프로그램 설정 시험 대역이 들어 있다. 검사가 아닌 일반 프로그램 실행에 실제 업무 경로를 넘기지 않는다. 실패 시 기록을 남기고 성공으로 바꾸지 않는다.

사용한 로컬 실행 조율 도구는 `.local/verify-unpacked-workdori-026.py`이며 배포나Git에 포함하지 않는다. 검사기를 바꾸거나 구형 업무일지 전용 검사를 통과로 바꾸지 않았고, 제품에 이미 내장된 위 진입점만 사용했다. 조율 도구 자체는 개발Python을 쓰므로 Python 미설치 다른PC를 검증한 것으로 해석하지 않는다.

### 같은 공유 ZIP의Qt200% 실행

위와 같은 대상/해시·격리·8단계 진입점을 사용하되 반드시 새 폴더에 다시 풀고 자식 EXE의 `QT_SCALE_FACTOR=2`로 실행한다.100% 시험 경로·보고를 덮어쓰지 않는다. 사용한 로컬 조율 도구는 `.local/verify-unpacked-workdori-026-200.py`이며Git/배포에는 넣지 않는다. 외부 Python/Qt경로 제거·시험 프로필·명시적 시험DB/설정·SQLite범위 보호와240초 실패 기준은 그대로다. 실행/읽기 실패나 미실행을 통과로 바꾸지 않는다.

각 프로세스가 보고한 `qt_scale` 또는 `scale`도2인지 확인한다.200% 확인 수는 통합104, 달력191/19, 통합 백업30/11/5, 마감30/33이다.100% 달력193개와의 차이는 `work_calendar/ui_verification.py`의 `devicePixelRatioF()==1` 조건 안에 있는 월력60:40비율 검사2개다. 이 항목들은 다크/라이트 각각 미실행으로 기록하고200%통과 수에 포함하지 않는다. 검사 조건을 없애거나 허용 범위를 넓히지 않는다.

논리640×480을 확인한 OCR·출고·업무일지·달력·마감 캡처의 실제 크기1280×960을 측정하고 이전100%의640×480과 대조한다. 이는 Qt배율2의 증거이며 Windows 디스플레이 설정 변경이나 다른PC·혼합DPI의 검증으로 해석하지 않는다. 작은 창에서는 본문 스크롤이 필요하다.

[실제200% 결과·미실행2개·제한](ZIP-RUN-0.2.26-QT200-VERIFICATION.md) · [공유 집계](qa/ZIP-RUN-0.2.26-QT200-summary.json). 기록 보존 단계에서 검사/빌드/ZIP생성을 새로 수행하지 않았다.

## 승인 후 보완한 달력 배치 검사기

```powershell
./scripts/verify-calendar-layout.ps1 -Name calendar-layout-new-run
$env:QT_QPA_PLATFORM='offscreen'
$env:QT_SCALE_FACTOR='1'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
$env:QT_SCALE_FACTOR='2'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q
```

위 환경변수는 검사 전용셸/프로세스에서 사용하며 실제Windows화면검사에는offscreen설정을 제거한다. 실행기는 controlled/native×100/200을 순차 실행하고 기존60:40엄격범위·공간제약·적용대상아님·미실행을 분리한다. 실제화면에 들어오지 않는 요청은 창을 화면밖으로 강제 확대하지 않는다. `passed_executed_checks`와 `all_applicable_passed`를 구분하고 모든 조합 통과로 확대해석하지 않는다. 불완전한 결과를 성공으로 기록하지 않는다.

통합 소스 연결 검사는 기존 `workdori_entry.py --verify-work-calendar <새 시험경로> --calendar-phase create/reopen`을 각 배율의 별도경로에서 실행한다. `passed_scope`는 기존기능이고 새 `month_layout`은 별도다. 이 소스검사기 변경을 이미배포한EXE의 새검사결과로 보고하지 않는다. 제품UI·DB·정식EXE를 수정하거나 새빌드할 필요는 없다.

[결과·상태의미·초기실패·범위](CALENDAR-LAYOUT-VERIFIER-20261115.md) · [집계](qa/CALENDAR-LAYOUT-20261115-summary.json).
