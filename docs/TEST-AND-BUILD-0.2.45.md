# 업무돌이0.2.45 / 출고3.63 — 판매 마감원장 시험·빌드

실제 업무DB·원문·개인설정 대신 명시적인 별도 시험경로와 합성 자료만 사용한다. 새 저장형식/모델/외부연동은 없다.

## 관련 검사 절차

```powershell
$env:QA_PLATFORM='offscreen'
$env:PYTHONUTF8='1'
.venv/Scripts/python.exe scripts/qa_integration.py customer-ledger
.venv/Scripts/python.exe scripts/qa_integration.py module:closing
.venv/Scripts/python.exe scripts/qa_integration.py module:common-backup
.venv/Scripts/python.exe scripts/qa_integration.py reference
.venv/Scripts/python.exe scripts/qa_integration.py module:runtime
```

실제 Windows Qt 검사는 QA_PLATFORM을 제거한 일반 사용자 세션에서 실행한다. 네이티브GUI 검사기는 동시에 두 개 실행하지 않는다. 제한실행환경의 RPC·트레이·단축키 실패와 제품 문제를 구분하며 제품 권한상승·보안우회는 추가하지 않는다. 시험기가 DB경로·레지스트리 쓰기·네트워크 경계를 제한한다.

## 실제 EXE 절차

```powershell
.venv/Scripts/python.exe scripts/build_integration_release.py Workdori-0.2.45-customer-ledger-final
$env:QA_QT_SCALE='1'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.45-customer-ledger-final/업무돌이-0.2.45.exe customer-ledger monthly-closing annual-closing module backup
$env:QA_QT_SCALE='2'
.venv/Scripts/python.exe scripts/verify_integration_exe.py releases/Workdori-0.2.45-customer-ledger-final/업무돌이-0.2.45.exe customer-ledger
```

폴더는 새 이름으로 만든다. 위 절차의 존재만으로 실행/통과를 의미하지 않는다. 실제 실행 결과는 아래 정제결과와 일지에 기록한다.

원장 프로브는 기존 도구메뉴 → 조회/거래처 → 저장근거 → 제외/미확인 → 조건변경/빈상태 → 선택한 한곳 미리보기 → 작은창 → 정상종료를 검사한다. 이어서 실제 통합백업·손상 중간교체 오류 주입 원복·복원·별도 재실행에서 원본 BLOB/DB전체논리값·판매 당시 금액/이력·일지/달력 완료색상을 비교한다. 실제 업무자료는 사용하지 않는다.

EXE 자식PATH에서 Python을 제외한다. 개발PC에 Python이 설치돼 있으므로 Python미설치 클린PC 검증으로 표현하지 않는다. 캡처는 실제EXE의 합성 Qt클라이언트 화면이며 Windows 전체데스크톱 캡처는 아니다.

## 실제 결과 위치와 판정

정제된 실행목록·항목수·미실행/진단·배포 지문은 `qa/CUSTOMER-LEDGER-DB12-summary.json`에 기록한다. 최초15통과/1실패는 시험 입력의 계산연결 누락이며 정상 수정절차를 사용하는 시험으로 보완했다. 최종17은 Windows/offscreen 반복분을 중복 합산하지 않는다.

초기 마감77·백업110·통합연결 검사의 일부는 다른 새 시험/프로브를 추가하는 동안 실행되어 전체소스 지문이 달라졌다. 해당 결과는 당시 실행결과로 보존하고 최종17·입력보호1과 실제 최종EXE 실행을 구분한다. 전체코어/라이브러리를 전수검사한 것으로 보고하지 않는다. offscreen 실제캡처 skip과 별도EXE의 네이티브캡처 결과도 섞지 않는다.

첫 빌드 후보는 마지막 툴팁 안전표시 보완 중 생성됐으므로 최종전달본으로 사용하지 않는다. 정지된 최종소스 지문으로 새 `-final` 폴더에 다시 빌드하며, 기존0.2.44와 첫 후보를 덮어쓰지 않는다.

RPC 내부 원인·다른PC/클린PC·물리DPI·장기/대량업무·공식 양식/인쇄/팩스는 미검증 또는 보류다. 기존DB12와 백업정책을 유지하며 실제업무DB 변환 성공을 주장하지 않는다.

## 확인된 소스 결과

| 범위 | 결과 | 근거 실행 |
| --- | --- | --- |
| 기존/월간/연간/원장 마감 | 77통과 | `run-183457-504123-7e558381` |
| 최종 원장 집중 | offscreen17·Windows17통과 | `run-183632-395978-284c44a7`, `run-183716-224251-0825a9de` |
| 출고 미저장 입력 보호 | 1통과 | `.local/customer-ledger-implementation/input-protection/result.xml` |
| 공통백업·옛백업 호환 | 110통과 | `run-183152-529760-12c20962` |
| 기준정보·출고·제이엘·OCR 검수 | 194통과 | `run-183254-150088-04fc02ad` |
| 기존 통합 연결 | 146통과/1skip | `run-183254-135325-d8687310` |

고유 선택 검사529통과/1skip. 최종17은 위77의 원장16과 겹치며1건은 툴팁 검사 추가다. 플랫폼 반복을 더하지 않는다. 백업/통합연결 실행은 진행 중 추가한 프로브/새 시험과 마지막 툴팁 표시 보완으로 전체manifest가 바뀐 중간 실행이며, 최종17·입력보호1 및 최종EXE 결과와 구분한다. 백업 구현 자체는 변경하지 않았다.

공통백업의 duplicate manifest 경고1은 손상ZIP 음성시험이 의도적으로 만든 경고다. 미실행1건은 `test_menu_capture_cancel_and_native_pixels_keep_shipping_data`로 offscreen에서 네이티브 캡처를 할 수 없어 skip했다. 별도EXE module49의 실제 캡처/취소/픽셀 결과로 해당 pytest skip을 통과로 바꾸지 않는다.

## 실제 최종 EXE

Qt100% `exe-flows-183931`: 10프로세스313항목 통과. 원장70(생성34/재실행36), 기존월간68, 연간76, 통합module49, 기존백업UI50(생성33/재실행12/돌아가기 후5)이다. 원장 프로브와 기존 월간/연간은 실제 통합복원·부분교체 오류주입 전체원복·별도재실행 값대조를 포함한다.

최종파일은 `releases/Workdori-0.2.45-customer-ledger-final/업무돌이-0.2.45.exe`, SHA256은 `4df9bc086e76482b96eaea0ab89ca834f5a929f36ce998a7061cf33daf1f0af6`이다. 빌드676파일 지문을 현재소스와 대조했다. Qt200%의 실제 결과와 정제캡처는 QA요약/일지에 별도로 기록한다.

Qt200% `exe-flows-184513`: 원장2프로세스70항목(생성34/재실행36) 통과. 실제 복원/전체DB·원본/당시판매값·일지·반복달력 대조 포함. 고배율에서는 목록/상세까지 본문을 스크롤하고 미리보기 표는 가로·세로 스크롤이 필요하다. 모든 정보를 첫 화면에 동시에 보여주는 검증은 아니다. 추가 합성HtmlDialog 측정에서 닫기/비활성 인쇄 버튼이 창 내부임을 확인했다.

최종 Qt100/200 합성 실제EXE 캡처12장은 `output/customer-ledger-0.2.45-final`에 보관한다. 원장/미리보기/제외/동명/빈결과/작은창 화면을 검토했다. 가용 최종로그에서 예외코드 관찰0이며 기존RPC 내부원인 해결을 뜻하지 않는다. 기존0.2.44EXE/안내·두모델 지문불변을 확인했다. 단독EXE·ZIP·커밋/게시는 하지 않았다.
