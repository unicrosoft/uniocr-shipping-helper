# 9단계 최종 통합·배포 — 업무돌이0.2.45 / 출고3.63

2026-11-22. 기준 커밋 `f03317af3ebd6266537b8013cccf95cd3f4c4fd3`. 승인하여 구현된 기능 범위의 통합 검증과 새 로컬 배포다. 파지·팩스·회사 양식·실제 인쇄/내보내기·STOCK은 보류한다. 7·8단계의 보류 항목까지 완료한 것이 아니다.

## 변경한 것

- 정상 업무 화면·업무 규칙·저장 계층 변경 없음. Qt200% 달력 자동검사가 두 행이 동시에 완전히 보여야 한다고 가정한 준비 오류만 보완했다.
- `src/uni_ocr/work_calendar/ui_verification.py`: 비선택 회차 하나를 완전히 노출한 다음 스크롤 기준을 기록한다. 실제 체크 후 저장값 변경·스크롤 정확한 일치·기존 선택 유지 검사를 함께 수행한다. 한 행도 온전히 확보되지 않으면 명시적으로 실패한다. 60:40 기준을 완화하지 않는다.
- `modules/calendar/tests/test_qa_scroll_setup.py`: 한 행만 보이는 경우, 완전한 행이 없는 경우, 다른 대상이 없는 경우의 회귀3건 통과. 제품 배치 변경이나 성공을 위한 시간 지연은 없다.
- 위 검사기 보완을 포함한 새 EXE를 별도 폴더에 재빌드했다. 같은0.2.45·3.63이며 업무 기능 추가/DB 변경은 없다. 소스 manifest677파일을 최종 EXE와 대조했다.
- 문서 변경: 이 보고서, `docs/qa/STEP9-INTEGRATION-0.2.45-summary.json`, `docs/RELEASE-START-0.2.45.txt`, `docs/DEVELOPMENT-JOURNAL.md`, `docs/DEVELOPMENT-QUEUE.md`. 포장/실행 산출물과 캡처는 Git에 넣지 않았다.

## 최종 파일의 실제 검사

| 대상 | 배율 | 프로세스 단계 | 검사 항목 | 결과 | 실행 근거 |
| --- | --- | ---: | ---: | --- | --- |
| final rebuilt EXE | Qt 100% | 34 | 1418 | 통과 | `exe-flows-191822` |
| final ZIP extracted EXE | Qt 100% | 8 | 704 | 통과 | `exe-flows-193038` |
| final ZIP extracted EXE | Qt 200% | 7 | 460 | 통과 | `exe-flows-192847` |

검사 항목은 프로브의 확인문 수다. 플랫폼 반복·생성/재실행의 중복을 고유 기능 수나 전체 단위테스트 수로 합산하지 않는다. 실제 일반 사용자 Windows 토큰에서 직렬 실행했다(관리자 아님). Qt 배율은 물리 Windows DPI/다른 모니터 인증이 아니다.

- 최종 Qt100%19범위: 우리 업체/거래처/장소, 제품/현재 단가, 계산/당시 값, AJ/KPP, 판매, 요청서/OCR/하차지 지정, 제이엘 요청문, 증빙 연속 검수, 업무일지, 달력, 통합 화면, 기존/월간/연간/거래처별 마감, 네이티브 캡처/단축키, 기존/통합 백업을 검사했다.
- 실제 백업 생성·무결성·일부 교체 실패 주입 후 전체 원복·복원·복원 전 돌아가기·별도 프로세스 재실행을 확인했다. 합성 DB 전체 논리값과 증빙 원본 해시, OCR 원문, 당시 단가/수기값/이력, 일지/할 일, 반복 달력의 완료·색상을 대조했다. 백업 생성만으로 성공 판정하지 않았다.
- 자식 프로세스는 시험 프로필을 명시하고 Python 경로를 제외했다. 실제 업무 DB·사용자 원문·개인 설정은 열거나 시험하지 않았다. 개발PC에는 Python이 설치되어 있으므로 Python미설치 클린PC 검증은 아니다.
- 다크/라이트·넓은/작은 창의 기존 검사와 캡처를 포함한다. 작은 창·고배율에서는 본문/표 스크롤이 필요하며, 첫 화면에 모든 정보가 동시에 보인다는 보장은 아니다.

달력의 별도 레이아웃 판정(각 실행의 60:40 적용 여부 포함):

- `exe-flows-191822`: pass=22, fail=0, space_constraint=0, not_applicable=2, not_run=0.
- `exe-flows-193038`: pass=22, fail=0, space_constraint=0, not_applicable=2, not_run=0.
- `exe-flows-192847`: pass=20, fail=0, space_constraint=0, not_applicable=4, not_run=0.

`not_applicable`은 해당 배치에 세로60:40이 적용되지 않는 경우이며 통과로 합산하지 않는다. 공간 제약·실패·미실행은 별도 필드로 유지한다.

## 초기 실패와 중간 결과

1. 초기 불변 EXE Qt100%34단계1417항목, 첫 ZIP Qt100%8단계703항목은 통과했지만 최종 재빌드 결과와 구분한다.
2. 초기 ZIP Qt200% `exe-flows-190824`: 실제 캡처 누름 이벤트 대기에서 시간 초과,45항목 후 중단. Windows 오류5 또는 제품 결함으로 확정할 증거는 없다. 같은 EXE를 바꾸지 않은1회 재검사 `exe-flows-191328`은49항목 통과했고, 별도 최소 네이티브 입력3회도 좌표/픽셀 일치로 통과했다. **최초 시간 초과의 정확한 원인은 미확정**이다. 반복해서 성공한 결과만 남기지 않는다.
3. `exe-flows-190949`: OCR검수69·원장70항목은 통과, 달력은129항목 후 두 번째 완전 노출 행 접근에서 IndexError로 중단했고 재실행은 미실행이다. Qt200%에서 한 행만 완전히 보이는 검사 준비 조건이 원인이다. 위 검사기 보완 후 소스 달력253+19=272항목을 통과했고 최종 EXE/ZIP 검사를 다시 수행했다.
4. RPC 내부 원인은 여전히 미확정이다. 가용 최종 로그의 예외코드 관찰 결과와 기능 통과를 분리하며, 모든 first-chance 예외를 수집했다거나 RPC가 해결되었다고 판단하지 않는다.

## 저장·호환성·보존

- 출고DB12·업무일지1·달력2·통합백업1 유지. 이번 전환/초기화/마이그레이션 없음.
- 기존 일일·전체·통합 백업, 옛 백업의 읽기/복원·현재 새 영역 보존·연결 재확인·복원 전 보관 정책을 유지한다. 기존 저장 위치 묶음으로만 복원하는 보호 경계를 바꾸지 않았다. ZIP 전달이 다른PC 업무자료 이전을 뜻하지 않는다.
- 기존0.2.44와 최초0.2.45 EXE·안내, 기존 모델 지문 불변. 기존 배포/초기 후보/초기 ZIP은 덮어쓰지 않았다.

## 최종 배포

- EXE: `releases\Workdori-0.2.45-step9-final-20261122/업무돌이-0.2.45.exe`
- 실사용 ZIP: `releases\업무돌이-0.2.45-실사용-최종점검-20261122.zip`
- ZIP 180,079,636바이트, 112파일. 실행파일·전체/간단 사용안내·배포정보·본체 및 제3자 라이선스만 허용목록으로 포장했다. 라이선스 폴더에 섞인8개Python코드/캐시만 제외하고 실제107개 고지 문서는 보존했다. 기존 모델은 실행파일 안에 포함되며 새 모델/네트워크 다운로드는 없다.
- DB·원문·증빙·개인설정·시험자료·로그·느슨한 모델/캐시 미포함. CRC 및 압축 해제 전체파일 SHA-256 일치, 실행 후에도 내용 불변을 확인했다.
- EXE SHA-256: `e846b2aedc9b03a29fe125ed5b3bc03b37e0ba23cc088989be1770e92d1d37ec`
- ZIP SHA-256: `72d221df1cb2bc2967a79f2447a06200bffe2b1afd4798486e51800b499f49fb`
- 실제 최종 EXE Qt클라이언트 합성 캡처: `output/step9-0.2.45-final/`. 전체 Windows 데스크톱 캡처가 아니다.
- 정제 실행표/지문/진단: [QA 요약](qa/STEP9-INTEGRATION-0.2.45-summary.json). 원시 시험 자료는 `.local/integration-qa/`에만 보관하며 Git 대상이 아니다.

## 재검증·빌드 절차

```powershell
$env:QT_QPA_PLATFORM='offscreen'
.venv/Scripts/python.exe -m pytest -c modules/calendar/pytest.ini modules/calendar/tests/test_qa_scroll_setup.py
Remove-Item Env:QT_QPA_PLATFORM
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.45-step9-checker-final
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.45-step9-checker-final/업무돌이-0.2.45.exe reference catalog calculation pallets sales request destination review jl proof-queue journal calendar workspace closing monthly-closing annual-closing customer-ledger module backup
```

빌드 경로는 새 이름으로 지정하고 기존 폴더를 덮어쓰지 않는다. 그 뒤 위 최종 ZIP을 새 폴더에 풀고 해당 EXE로 Qt100% `module workspace journal calendar customer-ledger`, Qt200% `module review customer-ledger calendar`를 각각 직렬 검사한다. 시험 프로필을 생성하는 기존 검사기만 사용한다. 일반 실행으로 실제 업무 저장소를 시험하지 않는다. 포장은 명시 파일 목록만 사용하고 임시ZIP → CRC/경로/구성 검증 → 최종 확정 → 새 폴더 해제/전체 해시 대조 순서다. 명령의 존재는 실행 통과를 뜻하지 않으며 위 표가 이번 실제 결과다.

## 남은 범위

다른PC/Python미설치 클린PC, 물리100/125/150/200%DPI·혼합모니터, 실제 업무DB·장기/대량/동시수정 성능, 단독EXE 재빌드, 모든 라이브러리/코어 전수검사, 물리 프린터/팩스는 미검증이다. 파지·팩스/일괄전송·공식회사양식/실제인쇄·STOCK은 계속 보류한다. 이번 작업에서 Git 커밋/업로드는 하지 않았다.
