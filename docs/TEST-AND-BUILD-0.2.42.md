# 업무돌이0.2.42 / 출고3.60 / DB12 검사·빌드

실제 업무 DB·원문·개인 설정을 열지 않는다. 별도 합성 자료와 새 `.local` 폴더만 사용한다. 네트워크/사용자 저장소/시작 프로그램 쓰기를 검사기에서 차단한다. Windows UI 검사는 관리자 권한 없이 일반 사용자 데스크톱에서 직렬 실행한다. 기존 GUI 검사와 동시에 실행해 잠금에 걸린 검사는 미실행이지 통과가 아니다.

## 독립 저장 검사

```powershell
$env:PYTHONPATH='libraries/uni-data/src;libraries/uniocr/src'
.venv/Scripts/python.exe -m pytest libraries/uni-data/tests -q --basetemp=.local/sales-library-NEW
```

새 판매 검사는 전체 품목/직접 날짜/미정 사본/활성 기준정보/수기 금액/정확한 큰 수/업체·세금 소계/100건 초과/실제 카탈로그 단가 변경/원출고 변경/다른 연결의 경쟁 저장/동일 출고·작업 키 중복/정정·취소·재검수·재확정/불변 이력/DB11 명시 전환/별도 프로세스를 포함한다.

## 실제 화면·백업·회귀

```powershell
.venv/Scripts/python.exe scripts/qa_integration.py sales
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py calculation
.venv/Scripts/python.exe scripts/qa_integration.py pallets
.venv/Scripts/python.exe scripts/qa_integration.py reference
```

Windows 파일 잠금 주입은 의도한 오류 코드뿐 아니라 모든 파일의 복원 전 지문과 다음 프로세스 복구도 일치해야 통과한다. 실패의 스택과 남은 내구성 복구 정보를 검사 폴더에 보관한다. 오류가 우연히 다시 안 났다는 이유만으로 과거 접근 거부/RPC의 원인이 해결됐다고 기록하지 않는다. 재검사는 기존 실패 시도를 지우지 않고 새 폴더에 남긴다.

## 실제 소스/EXE 흐름

```powershell
.venv/Scripts/python.exe scripts/verify_integration_exe.py source sales
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.42-sales-db12-final
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.42-sales-db12-final/업무돌이-0.2.42.exe sales workspace module calculation pallets reference backup
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.42-sales-db12-final/업무돌이-0.2.42.exe sales
```

`sales`는 실제 통합 메뉴/후보/검수·날짜 입력/사본/정정/취소 후 다시 검수·대조·재확정, 원문/수기 금액/전체 이력, 작은 창·고정 조작을 검증한다. 연결을 정상 종료한 뒤 동일 프로그램 코드의 통합 백업/부분 실패/되돌리기/실제 복원을 수행하고 별도 프로세스로 다시 열어 데이터와 소계를 대조한다. 생성만으로 복원 통과를 표시하지 않는다.

실제 EXE 시험 프로필에서는 PATH에서 Python을 제외한다. 검사 PC에 Python이 설치되어 있으므로 별도 Python 미설치 클린 PC 검증과는 구분한다. Qt200%는 Windows 디스플레이 설정 자체의200%/혼합 DPI와 다르다.

기존 배포본은 덮어쓰지 않는다. 현재41개 의존성과2개 모델 지문을 확인하며 새 모델/엔진/외부 서비스를 도입하지 않는다. 소스 manifest와 실제 EXE 해시·빌드 환경 파일을 함께 보관한다.

## 최종 결과

최종 실제 실행 결과와 미검증 범위는 검사 완료 후 아래 및 `qa/SALES-DB12-summary.json`에 추가한다. 진행 중 실행이나 재검사 예정 항목은 통과로 집계하지 않는다.

## 실행 결과 — 2026-11-22

| 구분 | 최종 결과 | 실제 범위 |
|---|---|---|
| 독립 uni-data |151통과/실패·오류·skip0 | Qt/앱/OCR 엔진 import 차단, 합성 DB만 사용 |
| Windows 소스 |451통과/실패·오류·skip0 |판매7·공통백업88·계산10·AJ/KPP5·기준정보/출고/JL194·통합147 |
| 열 폭 보완 후 판매 UI |7재통과 | 기존451의 판매7을 다시 확인한 횟수이며 별도 총계에 중복 가산하지 않음 |
| 최종 EXE Qt100% |8프로세스 단계/689검사항목 통과 |판매 생성/재실행, 여덟 화면, 실제 OCR, 업무일지·달력 생성/재실행 |
| 최종 EXE Qt200% |2프로세스 단계/56검사항목 통과 |판매·실제 복원·재실행, 거래처 최소폭, 고정 버튼·작은 창 |
| 보조 frozen 회귀 |12단계/309항목 통과 |검사기 수정 전 별도 EXE의 실제 OCR·계산·AJ/KPP·기준정보·공통백업UI/복원/되돌리기·마감. 최종과 업무 소스 지문은 같고8개 검사 파일만 다름 |

자동 테스트 사례와 EXE 절차 속 검사 항목은 서로 다른 단위이며 합쳐 통과 개수로 표현하지 않는다. 최종745개 EXE 항목에는 위 보조309개를 더하지 않는다. 모든 실제 실행은 명시적인 합성 프로필/DB 경로를 사용했고 PATH에서 Python을 제외했다. 다른 PC에서 실행한 결과는 아니다.

최종 소스648파일이 빌드 manifest와 일치한다. 모델2개·의존성41개 지문을 빌드에서 확인했다. 구0.2.41EXE와 그 사용안내도 변하지 않았다. 최종 SHA256은 `2790ac115b354745cd422d2d8ff831283ea4a2b821a01514f39b145a92a62b69`, 크기는180,393,519바이트다.

### 최초 실패와 조치

- 새로운 판매 소스 캡처가 수동 출고의 미생성 요청서 표를 조회한 문제는 요청서 보유 여부에 따른 경계로 수정했다. 이후 독립/실제 GUI/EXE 모두 재검증했다.
- 새 검사기의 API/자료형/복제 작업ID/선택적 설정 파일 가정과 기존 전환 문구를 바로잡았다. 정식 검증값·원문·이력·거부 조건은 줄이지 않았다.
- 첫 공통 백업 실행은86통과/2실패였다. 한 건은 새 검사의문자열 경로를 Path로 보지 않은 오류였고, 다른 한 건은 Windows 파일 잠금 주입 뒤 되돌리기 중 추가 접근 거부였다. 후자는 개입 주체/정확한 원인 미확정이다. 남은 합성 복구 정보를 별도 프로세스에서 처리해 네 파일 모두 복원 전 지문과 일치했고 최종88건을 새 폴더에서 통과했다. 보안/잠금을 우회하거나 검사 실패를 성공으로 처리하지 않았다.
- 동시 GUI 잠금으로 거부된 통합 검사 요청1회는 미실행이다. 이후 직렬 전체147건이 통과했다.
- 최초 frozen 통합 검사에서는128개 검사 후 기존7개 메뉴 단언으로 실패했다. 새8개 명시 키와 원래 Page 인스턴스 동일성을 검사하도록 보완하고 최종138항목을 통과했다. 업무일지/시작 대상 등 관련 검사기 기대값도8개로 갱신했으나 시작 대상·추가 특수 프로브 전체를 이번에 재실행한 것은 아니다.
- Qt200%에서 판매 거래처 열의 과도한 축소를 재현해 최소144논리px와 가로 스크롤로 보완했다. 표 폭 전체 동시 표시를 통과로 바꾸지 않았다. 긴 품목/상세는 기존 스크롤·툴팁으로 확인한다.

### 기록과 캡처

- 최종 source 순차 검사:`.local/sales-db12/native-final/`, 독립 결과:`.local/sales-db12/library-final2.xml`. 열 폭 보완 후7건:`.local/integration-qa/run-152607-781766-bff8ffab`.
- 최종 frozen Qt100%:`.local/integration-qa/exe-flows-153700`, Qt200%:`.local/integration-qa/exe-flows-153946`.
- 보조 frozen:`.local/integration-qa/exe-flows-153226`. 최초 실패/부분 파일 잠금 및 실제 복구는 별도 과거 검사 폴더와 `.local/sales-db12/access-failure-recovery.json`에 보존한다.
- [실제 EXE 일보/재실행](../output/sales-db12-0.2.42/sales-daily-100.png), [실제 검수창](../output/sales-db12-0.2.42/sales-review-100.png), [Qt200% 목록](../output/sales-db12-0.2.42/sales-rows-200.png), [Qt200% 고정 조작](../output/sales-db12-0.2.42/sales-review-200.png). 합성 자료이며 실제 업무 자료가 아니다.
- [정제 결과](qa/SALES-DB12-summary.json), [실제 구현·복원 정책](SALES-DB12-IMPLEMENTATION.md).

### 미검증·운영상 제약

실제 회사 DB 전환/장기 실사용/다른 PC·Python 미설치 클린PC/물리 Windows 배율·혼합 모니터/전체 코어 및 추가 특수 프로브 전수는 미검증이다. Qt200%와 좁은 창은 세로/가로 스크롤을 사용한다. 이번에 새로 빌드한 것은 통합 EXE이며 구 단독 배포본은 그대로 보존한다. RPC 내부 원인과 최초 추가 접근 거부 원인은 미확정이다. 현재 가용 로그에서 보이지 않았다는 결과를 원인 해결이나 모든 first-chance 예외의 부재로 단정하지 않는다.

DB12를 연 뒤 구 EXE로 돌아갈 때에는 전환 전 보관본을 사용해야 하며, 그 보관본에는 이후 새 작업이 없다. DB11 이하 백업 복원은 현재 판매 보존 정책이므로 과거 자료 전체 시점으로 판매까지 되돌리는 동작과 다르다. 연결 경고를 확인한다. 중단 복구 정보와 복원 전 보관본은 실패 중에 삭제하지 않는다.

이번 작업에서 Git 커밋/게시·실사용 ZIP·회사 양식 출력·수금/세액/분할/반품 기능을 만들지 않았다.

## 복원 접근 거부 후속 조사

최초 오류의 의도한 잠금과 추가 거부를 구분하고 검사기 추적/오류 주입을 보완했다. 제품/DB12/기존 EXE는 그대로다. 백업92건·두 위치 반복32회·동일 EXE 실제 복원/재실행106항목을 통과했다. 최초 추가 거부의 정확한 주체/조건은 미확정이며, [후속 조사 보고서](RESTORE-ACCESS-DB12-INVESTIGATION.md)에 확정·재현·미확정을 구분했다.
