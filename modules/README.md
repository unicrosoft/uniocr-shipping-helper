# 달력 모듈 추가 — 업무돌이0.2.21

`src/uni_ocr/work_calendar`는 범용 날짜 일정의 독립 기능 영역입니다. `rules.py`는 조회 기간의 반복 날짜 계산, `store.py`는 별도 WDCA/형식1 저장, `editor.py`는 입력·보호, `views.py`와 `page.py`는 월/주/일 UI를 담당합니다. 기존 출고DB7·업무일지DB1·OCR/증빙/배차 라이브러리는 소유하거나 변환하지 않습니다. 저장소는 composition에서 지연 생성·테마 연결·종료 정리를 수행합니다.

단독 검사: `.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests -q`

기존 출고 백업에 달력을 자동 포함하지 않으며 별도 저장 위치와 실제 검사 범위를 [달력 문서](../docs/CALENDAR-0.2.21.md)에 기록합니다. [빌드·네이티브 재실행 검사](../docs/TEST-AND-BUILD-0.2.21.md)는 시험DB만 사용합니다.

이전 모듈 안내는 아래에 보존합니다.

## 업무돌이 0.2.18 전체 모듈 UI

공통 UI는 opt-in 표시 계층으로 조립하며 기존 단독 실행 기본 스타일과 전역 팔레트는 바꾸지 않는다. runtime의 새 표시 검사22사례와 기존 업무일지·입력·현황·증빙·백업 검사를 재사용한다.

[적용·실제 검증·제한](../docs/WORKSPACE-UI-0.2.18-VERIFICATION.md) · [테스트·빌드](../docs/TEST-AND-BUILD-0.2.18.md)

이전 기록은 아래에 보존합니다.

## 업무돌이0.2.17 업무일지 UI

승인한 상단 날짜/새 기록·640px 좌우 목록/본문·편집 영역 하단 고정 조작을 기존 페이지에 적용했다. 신규 `modules/journal/tests/test_review_layout.py`는 실제 작업 공간의 빈 날짜/32기록/미저장/저장 거부/대비/키보드 흐름을 시험 DB로 검사한다. 기존 저장·입력 보호·확인창·모듈 경계 검사는 유지한다. [실제 결과·화면·제한](../docs/JOURNAL-UI-0.2.17-VERIFICATION.md)과 [검사·빌드](../docs/TEST-AND-BUILD-0.2.17.md)를 따른다. 독립 라이브러리 전체 검사는 반복하지 않는다.

## 업무돌이 0.2.16 기동 수명 수정

백업 종료 신호 이후 네이티브 정리까지 작업 객체를 보존한다. 새 `modules/backups/tests/test_worker_lifetime.py`와 태그 있는 시험 DB 전용 `scripts/verify_startup_restarts.py`로 수명 경계·당일 백업 존재 조건의 반복 재실행을 확인한다. [실제 결과·한계](../docs/STARTUP-0.2.16-VERIFICATION.md)와 [검사·빌드](../docs/TEST-AND-BUILD-0.2.16.md)를 참조한다. 출고 형식7·업무일지 형식1·독립 라이브러리와 기존 단독 EXE는 유지한다.

## 업무돌이 0.2.15 확인창 가독성

두 업무일지 확인창에만 명시적 테마를 적용했다. [재현/통과/실패/제한](../docs/WORK-JOURNAL-0.2.15-VERIFICATION.md)과 [이번 수정의 검사·빌드](../docs/TEST-AND-BUILD-0.2.15.md)를 따른다. 확인창 검사는 통과했지만 기존 기동 중단으로 전체 EXE 재실행 검증은 실패했다. 이전 UI 설계와 업무 규칙·저장 형식은 유지한다.

## 업무일지 균형형 — 업무돌이 0.2.14

`work_journal`은 출고·OCR 의존성이 없는 별도 로컬 저장과 페이지다. 조립부가 저장소 수명을 소유하고 PageMenu의 단일 페이지 보관을 재사용한다. 출고 DB 형식7과 단독 실행은 유지한다. [저장/사용 설계](../docs/WORK-JOURNAL-V1.md)와 [검사·빌드 절차](../docs/TEST-AND-BUILD-0.2.14.md)를 참조한다. 기존 출고 백업은 업무일지 파일을 포함하지 않는다.

`./scripts/test-journal-module.ps1`은 업무일지33검사와 기존 조립/신규 경계40검사를 순차 실행한다. `verify-journal.ps1 -Release <새 통합 배포 폴더>`는 Qt100/200별 생성·재실행 프로세스와 실제 OCR·출고 데이터 보존을 시험 자료로 확인한다. 전체 라이브러리 검사는 반복하지 않는다. [균형형 UI 적용 설계](../docs/WORK-JOURNAL-BALANCED.md)와 [실패·제한을 포함한 검증](../docs/WORK-JOURNAL-0.2.14-VERIFICATION.md)을 함께 확인한다.

## 업무돌이 0.2.11 통합 탭

[실제 연결·검증·제한](../docs/WORKSPACE-0.2.11-VERIFICATION.md)과 [검사·빌드 절차](../docs/TEST-AND-BUILD-0.2.11.md)에 모듈별 페이지 수명/미저장 이동 거부/진행 OCR/테마 경계를 정리했다. `verify-workspace.ps1`는 통합 EXE만 시험 DB와 합성 자료로 검사한다. 기존 목록 모드·단독 진입점·DB 형식7은 유지한다. 기존 실제 캡처 드래그 검사의 Windows 입력 거부 실패를 다른 흐름 통과로 대체하지 않는다.

## 3.44와 3.45 증빙 연속 검수

[3.45 테스트·빌드 안내](../docs/TEST-AND-BUILD-3.45.md)에 변경 경계의 검사와 두 EXE 빌드 절차를 모았다. 현재 조회 조건 전체 ID 수집,105건 목록 유지, 파일별 확인 저장·업무 완료·수동 이동, 메모 보호와 최신 자료 재검수 진입점을 다룬다. 재검수는 기존 자료 재읽기이며 OCR을 자동 실행하거나 확인·완료 상태를 바꾸지 않는다.

`verify-proof-queue.ps1 -Release <새 배포 폴더>`는 출고 단독/업무돌이 EXE를 Qt100%·200%에서 순서대로 검사한다. 매번 새 시험 DB·합성 파일·설정을 사용하고 시험 폴더 밖 SQLite 연결을 차단한다. 기존 `test-proof-module.ps1`의 증빙 모듈35개 검사와 관련 루트 회귀138개 결과는 [3.45 검증](../docs/PROOF-RECHECK-3.45-VERIFICATION.md)에 구분한다. EXE·검사 로그·실제 DB·모델은 Git 업로드 대상이 아니다.

## 3.42 균형형 화면 검사

`./scripts/test-dashboard-module.ps1`은 기존 현황 집계·업무 이동과 균형형 배치·원문·기존 업무 수·스크롤·팔레트 그리기를 시험 DB로 확인합니다. 집계·정렬 및 라이브러리 API를 변경하지 않습니다.

최종 EXE는 `verify-dashboard.ps1`, `verify-input.ps1`, `verify-modules.ps1`, `verify-backup-flow.ps1`에 같은 배포 폴더를 지정해 **순서대로** 확인합니다. 네이티브 창·키보드·클립보드·전역 캡처가 공유되므로 GUI 검사를 동시에 실행하지 않습니다. [3.42 적용 결과](../docs/BALANCED-UI-3.42-VERIFICATION.md)에 각 검사와 초기 실패를 구분합니다.

## 3.41 입력·검수 단독 검사

`./scripts/test-input-module.ps1` — `modules/input`의 합성 자료/시험 DB로 명시적 반복값 선택·품목 편집·원본 연결·키보드·미저장 보호를 검사합니다. 기존 등록/검수/사전/현황/모듈 회귀와 구분합니다.

`./scripts/verify-input.ps1 -Release <새 배포 폴더>` — 출고 단독과 업무돌이 EXE의 Qt100%·200% 입력/검수 흐름을 검사합니다. 실제 OCR 연결은 `verify-modules.ps1`, 현황은 `verify-dashboard.ps1`, 백업은 `verify-backup-flow.ps1`로 별도 검증합니다. 라이브러리 전체 검사를 반복할 필요는 없습니다.

# 페이지 모듈과 메뉴판

업무돌이는 `PageSpec`을 받는 메뉴판이다. OCR/출고/DB를 import하지 않는다.
`desktop_composition.DesktopComposition`이 별도로 저장소·설정·페이지를 연결한다.

| 책임 | 코드 |
| --- | --- |
| 공통 디자인·일반 컨트롤·메뉴·창 이벤트 | `libraries/uni-ui` |
| 캡처·트레이·단축키·단일 실행·선택적 자동 실행 | `libraries/uni-desktop` |
| OCR 엔진·Word·숫자 후보 규칙 | `libraries/uniocr` |
| DB 접근·저장 계약·기존 업무 규칙 | `libraries/uni-data` |
| 실제 OCR 페이지·작업 컨트롤러 | `src/uni_ocr/ocr_page.py`, `ocr_runtime.py` |
| 실제 출고 페이지·요청서 워크플로 | `src/uni_ocr/shipping_page.py`, `shipping_controller.py` |
| 메뉴판 | `src/uni_ocr/workdori_app.py` |
| 별도 조립부 | `src/uni_ocr/desktop_composition.py` |

`OCRController(host, settings_store, startup_manager=...)`는 QMainWindow가 아니다.
같은 `OCRPage`와 worker를 단독 창과 메뉴판에서 사용한다. 작업 결과는 GUI 스레드의
구체적인 QObject 수신부 `OCRDelivery`를 통해서만 화면에 전달한다.
인식 엔진과 알고리즘은 기존 라이브러리 구현을 그대로 사용한다.

`ShippingPage(store, settings_path=..., ports=...)`는 저장소를 빌려 사용한다.
페이지가 임의 DB를 찾거나 생성·전환·닫지 않는다. OCR 문서 등록·공통 복사·창 복원·종료는
명시적인 `ShippingPorts`로 연결한다. 단독 UI에서는 OCR 전체 창을 불러오지 않는다.
`may_leave`는 검수/미저장 편집 중 전환을 거부하며, 종료는 기존 확인 절차를 거친다.

조립부는 `mode='ocr'|'shipping'|'menu'`를 지원한다. 저장소와 설정 경로는 필수 주입한다.
출고 단독 모드에는 기존 OCR 기능을 보조 페이지로 제공하지만, OCR 전체 창을 상속하지 않는다.
`mode='ocr'`에는 DB가 필요 없다. 실제 업무 DB나 기본 저장 위치를 조립부에서 탐색하지 않는다.

## 검사 순서

3.40의 현황·작업 이동은 `scripts/test-dashboard-module.ps1`로 독립 검사한다.
`shipping_dashboard`는 기존 일력 결과·배차·증빙·일정 판정을 읽기 전용으로 묶고,
같은 결과를 카드 건수와 목록 필터에 사용한다. 파레트 없음의 전표 제외는 조회만 바꾸고 저장된 업무는 유지한다.
`scripts/verify-dashboard.ps1 -Release <새 폴더>`는 두 EXE의 Qt100%·200% 카드/필터/포커스/좁은 창을 검사한다.
기존 `verify-modules.ps1`와 `verify-backup-flow.ps1`은 각각 OCR/업무 연결과 복원 수명을 별도로 확인한다.
새 현황 검사를 기존 기능 수에 시나리오별로 중복 합산하지 않는다.

완료 색상·일일 백업/복원은 출고 모듈에 속하며 공통 OCR/DB 라이브러리를 수정하지 않는다.
`scripts/test-backup-module.ps1`은 별도의 임시 DB로 핵심·중단·복원·UI 시나리오를 검사한다.
`scripts/verify-backup-flow.ps1 -Release releases/Workdori-modules-0.2.3-3.39`은
두 EXE의 같은 시험 흐름을 Qt 100%·200%에서 검사한다. 배율 반복을 기능 수로 합산하지 않는다.
3.39는 지금 전체 백업, 목록 구분, 복원과 되돌리기의 세 차례 실행 수명을 같은 검사에 추가했다.
수동·복원 전 묶음은 일일 보관 기간 정리 대상에서 제외하며, 기존 3.38 묶음은 원본 그대로 읽는다.
기존 모듈 회귀와 증빙/OCR 검사는 별도로 실행하며 전체 라이브러리 검사 결과로 확대하지 않는다.

개발용 명령은 PowerShell 7에서 실행한다. 일반 사용자가 명령이나 내부 파일을 편집할 필요는 없다.

```powershell
./scripts/test-change.ps1 -Scope ocr
./scripts/test-change.ps1 -Scope shipping
./scripts/test-change.ps1 -Scope ui
./scripts/test-change.ps1 -Scope desktop
./scripts/test-change.ps1 -Scope data
./scripts/test-change.ps1 -Scope proof
./scripts/test-change.ps1 -Scope all -Full
```

각 프로필은 변경 대상 검사 → 독립 모듈 실제 실행 → 업무돌이 조립 검사를 순차 실행한다.
배포 전에는 `-Full`로 기존 전체 회귀도 실행한다. 같은 데스크톱의 캡처/단축키 검사는 병렬 실행하지 않는다.
새 테스트는 기존 47기능 집계를 대체하거나 부풀리지 않고 별도 계약/조립 증거로 관리한다.

`modules/tests`는 엔진 없이 실제 페이지/UI 계약을 검사한다.
`modules/runtime/tests`는 실제 엔진과 독립/조립 모듈을 검사한다.
독립 프로필은 메뉴 앱 import를 금지하고, 모든 프로필에서 예전 전체 창 import를 금지한다.
DB는 임시 폴더에 기존 저장 계약인 `uni_data.shipping_store.ShippingStore`로 생성한다.
페이지의 저장 포트는 이 기존 서비스 계약을 받는다. 외부용 `uni_data.Database`는 연결을 숨기는
별도 API이며 UI에 그대로 주입하는 계약이 아니다. 기존 UI의 증빙/제이엘 서비스 연결을 전면 변경하지 않았다.
기존 업무 자료는 열지 않는다.

## 실행·빌드·배포 검사

```powershell
./.venv/Scripts/python.exe src/uni_ocr/ocr_entry.py
./.venv/Scripts/python.exe src/uni_ocr/shipping_entry.py
./.venv/Scripts/python.exe src/uni_ocr/workdori_entry.py
./scripts/build-modules.ps1
./scripts/verify-modules.ps1 -Release <새로 생성한 배포 폴더>
```

일반 사용자는 배포 EXE를 연다. 출고 화면의 첫 실행에서는 기존 자료 파일 또는 새 작업 폴더를
GUI로 선택하며, 이후 같은 위치를 사용한다. 현재 형식은 7이다. 이전 형식은 사용자가 승인하면 검증된 백업을 먼저 만들고 전환한다.
기존 사용자 DB를 임의로 찾아 열거나 생성하지 않는다. 기존 출고도우미 진입점과 배포는 유지한다.

## 증빙 모듈 (3.36)

`modules/proofs`는 전체 앱 창을 import하지 않는 독립 증빙 검사이다. 첨부 원본 보관 → 별도 로컬 프로세스 OCR → 원본/항목 대조 → 명시적인 사용자 확인 → 업무 화면 경고 갱신을 검사한다.
원본과 검수 저장은 `uni_data.proof_review`, 비교는 `proof_comparison`, 작업 실행은 `proof_ocr.ProofOCR`, GUI는 `proof_ui`/`proof_review_ui`가 맡는다. 기존 OCR 라이브러리·모델·숫자 규칙은 변경하지 않는다.

`-Scope proof`는 데이터 라이브러리 → 실제 증빙 모듈 → 출고 모듈 → 메뉴 조립 순으로 실행한다. 배포 EXE는 같은 진입점에서 `--proof-ocr-worker`로 독립 작업을 수행하며 DB 경로나 개인 설정을 전달하지 않는다. 원본 바이트와 OCR 결과는 파이프로만 전달한다. 이 내부 인자는 사용자가 직접 입력하는 기능이 아니다.

기존 47개 기능은 기존 카탈로그로 집계하고 증빙 OCR·검수·추적은 별도 신규 기능으로 검증한다. DPI·종류·실패·반복 시나리오를 각각 기능으로 중복 집계하지 않는다. 자동 완료·반복 팝업·마감은 추가하지 않는다.

### 3.37의 제한된 표 연결 보완 검사

이번처럼 증빙 표 연결만 수정할 때는 `scripts/test-proof-module.ps1`로 관련 검사만 실행한다.
라이브러리 전체와 모든 모듈을 포함하는 `test-change -Scope proof`를 이번 검사의 필수 절차로 사용하지 않는다.
`scripts/build-modules.ps1 -Modules menu,shipping`으로 영향을 받은 두 EXE만 새 폴더에 만들 수 있다.
`scripts/verify-proof-flow.ps1 -Release <새 폴더> -Config <비공개 시험 입력>`은 같은 증빙 흐름만 실제 EXE/Qt100%·200%로 확인한다.
검사용 입력 설정은 일반 사용자 기능이 아니며 업무 자료와 함께 Git/배포본에 넣지 않는다. 결과에는 원문/스크린샷을 남기지 않고 임시 DB 제거와 원본 보존 여부를 검사한다.
한 부 샘플의 표가 연결되어도 불확실한 머리글·품목 철자·문서 날짜는 확인 필요로 남긴다. 저장 형식은7 그대로이다.

독립 모듈과 메뉴 조립은 동일 페이지/컨트롤러를 사용한다. 새 EXE는 모드만 다르며
기존 `app.MainWindow`/`shipping_app.ShippingWindow`를 실행하지 않는다.
기존 단축키·트레이·자동 실행 설정 저장 계약은 공통 Windows 어댑터를 재사용한다.

[최종 실행 검증과 제한](../docs/WORKDORI-MODULES-VERIFICATION.md) ·
[사용자 안내](../docs/WORKDORI-MODULES-GUIDE.txt)
