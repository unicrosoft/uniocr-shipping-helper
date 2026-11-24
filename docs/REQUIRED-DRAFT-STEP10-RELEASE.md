# 순차 적용 10 — 통합 검사·배포 (2026-11-24)

업무돌이 **0.2.49 / 출고도우미 3.67**. 실제 업무 DB·원문·개인 설정 없이 합성 자료와 별도 시험 저장소만 사용했다. 이전 배포본은 별도 보존했다.

## 포함한 기능

- 필수 항목 빨간 별표·필수값에 따른 임시/정식 저장 구분. 실제 쓰기는 저장 버튼에서만 수행한다.
- 출고·KPP·할 일·직접 업무일지·달력의 별도 임시 사본, 임시 목록·검색·이어 쓰기.
- 거래처/제품 연결 전 장소·단가 보관. 연결은 직접 선택하며 정상 자료를 추측해 만들지 않는다.
- 닫기·화면 이동·표 입력·확대 입력·저장 실패의 입력 보호, 내용 저장과 업무 완료의 구분 안내.
- 저장 위치·실제 이력 한계·통합/단독 백업 포함 범위 안내. 시작 대상은 설정 저장 시 업무돌이로 전환한다.

## 저장·호환성

정상 출고 DB13 / 업무일지1 / 달력2 유지. 새 통합·출고 단독 백업은 임시 사본을 포함하는 형식2이며 이전 백업1도 지원한다. 출고 소유 임시 사본만 연결 전 장소/단가 첫 저장 때 검증한 백업 후1→2로 전환한다. 다른 모듈 사본은1이다. 옛 백업에 없는 현재 사본은 보존·재확인하며 자동 적용하지 않는다.
원문·증빙·수기 요청문·당시 단가·과거 완료 시각·이력은 기존 계층과 함께 보존한다. 업무일지 정상 본문의 과거 전체 이력을 새로 추가한 것은 아니다. 기존 복원 대상 위치 보호·일일 백업 정책·명시적 복원 승인도 유지한다.

## 소스 자동 검사 — 최초 실행과 재검사 분리

| 검사 | 최초 항목 | 통과 | 실패 | 미실행 | 근거 |
|---|---:|---:|---:|---:|---|
| 출고·OCR 전체 | 2084 | 2052 | 32 | 0 | `.local/integration-qa/run-134837-050922-0b0f47ff/result.json` |
| 통합 메뉴·설정 | 175 | 172 | 2 | 1 | `.local/integration-qa/run-135219-675758-9746a613/result.json` |
| 업무일지 | 71 | 71 | 0 | 0 | `.local/integration-qa/run-135007-582730-16b7fcc3/result.json` |
| 달력 | 149 | 149 | 0 | 0 | `.local/integration-qa/run-135007-486907-5d9b75de/result.json` |
| 통합 백업 | 162 | 161 | 1 | 0 | `.local/integration-qa/run-134646-356925-c539fd1d/result.json` |
| 출고 단독 백업 | 46 | 46 | 0 | 0 | `.local/integration-qa/run-135220-111979-36878471/result.json` |

- 최초 출고·OCR32건 및 통합 화면2건의 실패를 보존했다. 현재 버전/DB13, 기존 마감 메뉴3개, 필수 항목 설명 툴팁, 명시적인 이전 DB 전환 승인을 검사기에 반영했다. 전환 실패 주입도 승인 플래그를 명시해 실제 변환 단계에서 검증하도록 보완했다. 기본 무승인 열기 차단도 그대로 검사한다.
- 수정·분리한 Windows 재검사 **39건 + 통합 화면2건 통과**. 최초 미실행 통합 네이티브 캡처1건도 Windows에서 별도 통과했다. 원래 전체2084건을 보완 후 처음부터 모두 반복한 것은 아니다.
- 최초 캡처는 `cursor_position_mismatch (Windows error 0)`, 일부 단축키는 등록 실패, 메모 복사는 대기 시간 초과였다. 같은 제품 코드의 독립 직렬 재검사에서는 통과했다. 검사 실행 간 자원 경합 가능성과 환경 영향을 구분하며 정확한 최초 원인은 확정하지 않는다.
- 연결 전 사본 저장2건 중 하나는 전환 전 백업 폴더 확정 `os.rename`의 WinError5가 기록됐다. 원본/입력 보존과 실패 안내는 유지했으며 재시도·지연·권한 완화는 제품에 넣지 않았다. 새 프로필 재검사 통과를 원인 해결로 간주하지 않는다.
- 통합 백업 최초1건은 오류 주입 전 설정 파일 준비(QSettings 동기화)에서 실패했다. 해당 검사는 독립 폴더3곳에서 각각 통과했다. 최초 점유 주체·정확한 원인은 미확정이다. 이 최초 실행 도중 QA 진단 코드가 바뀌어 `source_unchanged=false`였으며 실제 백업 업무 코드는 바뀌지 않았다.
- 재검사 실행기 최초2개 실행은 TEMP/TMP 같은 폴더를 중복 생성해 시작 전에 종료됐다. 실행기만 고친 뒤 새 폴더에서39+2건을 실제 실행했다. 미실행을 실패한 제품 검사나 통과로 세지 않는다.
- 소스 실제 UI 흐름: 백업 생성→복원→별도 재실행→복원 전 상태 복귀3단계174점검, 업무일지/달력 저장·재실행4단계449점검 통과.

## 최종 EXE 실제 실행

| 배율 | 프로세스 단계 | 점검 | 결과 |
|---|---:|---:|---|
| Qt 100% | 36 | 1597 | 전체 통과·각 프로세스 정상 종료·frozen=true |
| Qt 200% | 15 | 1017 | 전체 통과·각 프로세스 정상 종료·frozen=true |

달력 월력 배치 평가는 기능 검사와 별도다. 공간 제약·비적용·미실행을 통과로 합치지 않는다. 작은 창의 좌우 배치에는 세로60:40 비율이 적용되지 않는다.

| Qt 배율 | 통과 | 실패 | 공간 제약 | 비적용 | 미실행 |
|---|---:|---:|---:|---:|---:|
| 100% | 22 | 0 | 0 | 2 | 0 |
| 200% | 20 | 0 | 0 | 4 | 0 |

Qt100은 OCR·출고·요청서 검수·하차지 직접 지정·제이엘·증빙 연속 검수·업무일지·달력·백업·기준정보·계산·AJ/KPP·판매·월간/연간/거래처 원장 등20범위를 포함한다. Qt200의 실제 범위는 아래 실행 목록을 기준으로 한다. 외부 Python 경로/PYTHONHOME/PYTHONPATH를 제외하고 실행했다.
백업 검사는 실제 사용자 승인창→정상 종료→닫힌 저장 계층에서 복원→새 프로세스 실행과 복원 전 상태 복귀를 확인했다. 출고/업무일지/달력 및3개 임시 파일을 SQL 덤프로 대조하고, 첨부·OCR 원문·완료/변경 이력 보존을 포함한다. 일곱 임시 종류를 실제 편집창에서 저장·불러오며 정상 업무 등록이나 자동 완료를 발생시키지 않는지 확인했다.
첫 시험 EXE는 업무일지 검사기의 예전 “빈 본문이면 버튼 비활성” 조건에서 중단했다. 날짜만 있는 입력은 승인된 임시 저장이며 빈 정식 기록은 금지한다. 이 QA 조건과 날짜 전용 임시 사본 검사를 보완해 **r2로 별도 재빌드**한 뒤 위 최종 EXE를 검증했다. 첫 후보도 덮어쓰지 않았다.
빌드·검증 소스 지문 일치. EXE SHA-256 `c9dd54343e9ccc6080f6b6485e36a4a9847a898b40953951b657c3f86ee9870c`. 잠금 의존성41개·기존 로컬 모델2개 확인. 모델/인식 방식·업무 저장 형식/판정은 바꾸지 않았다.

- Qt100: `.local/integration-qa/exe-flows-141125/result.json` — module:run, workspace:run, request:run, review:create, review:reopen, destination:create, destination:reopen, jl:run, proof-queue:run, journal:create, journal:reopen, calendar:create, calendar:reopen, backup:create, backup:reopen, backup:returned, reference:create, reference:reopen, catalog:create, catalog:reopen, calculation:create, calculation:reopen, pallets:create, pallets:reopen, movements:create, movements:reopen, sales:create, sales:reopen, closing:create, closing:reopen, monthly-closing:create, monthly-closing:reopen, annual-closing:create, annual-closing:reopen, customer-ledger:create, customer-ledger:reopen
- Qt200: `.local/integration-qa/exe-flows-142240/result.json` — workspace:run, review:create, review:reopen, destination:create, destination:reopen, jl:run, proof-queue:run, journal:create, journal:reopen, calendar:create, calendar:reopen, backup:create, backup:reopen, backup:returned, module:run

## 변경 파일과 절차

이번10단계 제품 변경은 버전 표시(`module_launcher.py`, `product_version.py`, Windows 버전 리소스)이다. 기존1~9단계 구현을 포함해 빌드했다. QA는 `draft_backup_probe.py`, `workspace_backup/probe.py`, `work_journal/probe.py`와 위 실패 검사/구형 화면용 `request_verification.py`를 보완했다. 실제 업무 코드·DB/설정·원문은 변경하지 않았다.
재현 절차: `.venv/Scripts/python.exe scripts/qa_integration.py core`, `module:runtime`, `module:journal`, `module:calendar`, `module:common-backup`, `module:backups`. 전부 별도 프로필·SQLite 경로 감사를 적용한다. Windows GUI는 직렬 실행해야 한다. 원래 실행의 실패와 새로운 시험 폴더 재검사는 함께 보존한다.
빌드: `.venv/Scripts/python.exe scripts/build_integration_release.py <존재하지 않는 새 폴더명>`. 실행본 검사: `.venv/Scripts/python.exe scripts/verify_integration_exe.py <새 EXE 경로> <위 실행 범위>`; Qt200은 `QA_QT_SCALE=2`를 설정한다. 코드/개인 자료가 없는 허용 목록으로 포장하고 CRC·중복·경로·새 폴더 해제 후 모든 파일 SHA-256을 대조한다.
작업용 재검사/포장/최종화 실행기는 `.local/recheck-ui-step10.py`, `.local/recheck-backup-step10.py`, `.local/package-release-step10.py`, `.local/finalize-release-step10.py`에 있다. 일반 사용자 사용법은 배포본의 텍스트 안내로 제공한다.

## 남은 제한

- 다른 물리 PC·Python 미설치 클린 PC·실제 Windows 배율/혼합 모니터·장기 실무·한국어 IME 전 과정·Windows 고유 파일 선택기는 미검증이다. 백업 선택은 실제 Qt 파일 선택기로, 일부 OCR 입력은 시험 경로를 선택 경계에 공급해 확인했다. 개발 PC에서 Python 경로를 뺀 실행은 클린 PC 인증이 아니다.
- 다른 PC 로그인/재부팅 후 실제 자동 실행은 미검증이다. 현재 소스 설정/취소/대상 전환 검증과 구분한다. 실제 Windows 시작 등록은 개발 검증에서 변경하지 않았다.
- 실제 EXE640px 업무일지 화면에서는 왼쪽 목록·상단 탭 폭이 좁고 보조 안내가 생략된다. 주요 입력·저장·삭제 조작은 접근 가능하지만 목록/탭의 가독성에는 추가 개선 여지가 있다. 기능 검사 통과를 작은 창의 모든 읽기 편의가 완전하다는 의미로 해석하지 않는다.
- RPC 및 과거 화면 없는 Qt 종료 예외·간헐적 파일 접근 거부의 정확한 원인은 미확정이다. 수집 로그는 모든 Windows 내부 예외를 감시하지 않는다. 합성 진단 코드가 든 검사 fixture는 실제 RPC 관측으로 세지 않는다.
- 외부 프로그램이 파일을 계속 점유하면 복원/되돌리기 또는 사본 전환이 실패할 수 있다. 기존 복구 보관본·저널을 남기는 보호를 유지했다. 정상 복원 성공과 파일 점유 오류 주입은 별도 결과다.
- 출고 단독 EXE를 별도로 새로 빌드한 것은 아니며 기존 배포본을 보존했다. 이번 배포는 통합 EXE다. 팩스·실제 인쇄·회사 지정 양식·다른 PC 자료 이전 복원은 새로 구현하지 않았다.
- 최종 ZIP 압축 해제·실행 결과는 아래 포장 검증에서 따로 확인했다.

## 실사용 ZIP 압축 해제·실행 최종 확인

- ZIP: `releases\업무돌이-0.2.49-실사용-20261124.zip` (180,231,359바이트). SHA-256 `cd2c951998c13fe2102f689f334b3c5028b03335d0b1a27b695d5161fd8fa316`.
- 실행본: `releases\Workdori-0.2.49-draft-workflows-r2/업무돌이-0.2.49.exe`. EXE SHA-256 `c9dd54343e9ccc6080f6b6485e36a4a9847a898b40953951b657c3f86ee9870c`.
- 프로그램/라이선스/안내만 **112개 파일**. 업무 DB·원문·증빙·개인 설정·시험 자료·모델 단독 파일·로그·소스 파일을 포함하지 않았다. 실행 환경과 기존 모델2개는 EXE 내장분이다.
- CRC·경로/중복/연결 파일 검사와 새 폴더 압축 해제 후 모든 파일의 SHA-256을 대조했다. 실행 후에도 배포 폴더·해제본 파일은 모두 같았고 이전 배포본 지문도 일치했다.
- 해제한 EXE에서 외부 Python 경로를 제거하고 **4개 프로세스 단계/223개 점검 통과**. OCR·출고·업무일지·달력, 실제 백업·복원·복원 후 별도 실행·복원 전 복귀와7종 입력 사본을 검증했다.
- 검사 실행기 첫 호출은 `qa_native_lock` 보조 경로 누락으로 앱 시작 전에 중단됐다. 제품 검사는 미실행이었다. 실행기 경로만 보완한 뒤 위4단계를 실제 실행했다. 제품·EXE·ZIP은 바꾸지 않았다.
- 근거: `.local\integration-qa\exe-flows-143131/result.json`, `.local/release-step10/package/package-report.json`. 다른 물리 PC/클린 PC는 여전히 미검증이다.

### 실제 최종 EXE 화면 (합성 자료)

- [home-100.png](../output/qa/required-draft-step10-20261124/home-100.png)
- [journal-small-100.png](../output/qa/required-draft-step10-20261124/journal-small-100.png)
- [guide-100.png](../output/qa/required-draft-step10-20261124/guide-100.png)
- [working-copies-200.png](../output/qa/required-draft-step10-20261124/working-copies-200.png)
- [calendar-200.png](../output/qa/required-draft-step10-20261124/calendar-200.png)
- [unpacked-copies.png](../output/qa/required-draft-step10-20261124/unpacked-copies.png)
