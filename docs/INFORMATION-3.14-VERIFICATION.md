# 출고도우미 3.14 — 출고 정보 중심 UI

검증일: 2026-11-07. 기준 버전 3.13. 실제 업무 DB와 실제 요청서 샘플을 열거나 변경하지 않고 합성 자료로 검증했습니다.

## 변경한 것

- 오른쪽 상세를 기본 출고 정보(2열), 품목 표, 특이사항 원문, 업무 체크리스트, 접힌 보조 정보 순서로 정리했습니다. 긴 내용은 오른쪽 패널에서 스크롤하며 왼쪽 목록은 독립적으로 스크롤합니다.
- 품목 표는 품목·규격·수량·단위·비고를 표시합니다. 수동 등록·수정과 OCR 검수의 품목 입력창에서도 규격·비고를 입력·저장할 수 있습니다. 기존 품명에서 규격을 추측해 분리하거나 수량을 계산하지 않습니다.
- 신규 기본 체크리스트만 요청서 공유·물품 및 수량 확인·배차 접수·영수증 처리·전표 마감의 5개로 줄였습니다. 기존 출고의 9개/사용자 지정 업무·완료 시각·제외 여부를 그대로 두며 집계는 각 건에 실제 저장된 업무를 기준으로 합니다.
- 이전 형식은 검증된 백업을 먼저 만든 후 원자적 트랜잭션에서 두 품목 열만 추가합니다. 기존 행·이력 JSON·원본/OCR BLOB·사전·배차·접수·휴지통 테이블은 갱신하지 않습니다. 복원 시 이전 형식 파일 자체는 수정하지 않고 임시 복사본을 전환합니다.

## 검증한 것

- 전체 자동 테스트 **1097개 통과**, 실패·오류·건너뜀 0개. 첫 전체 검사에서 예전 버전 번호/신규 9개 업무/특이사항의 접힌 위치/작은 창의 첫 체크박스 위치를 기대하던 5개 검사가 실패했습니다. 요구사항이 의도적으로 바꾼 기대값만 수정하고 전체 검증을 다시 실행했습니다. 상태/이력/원문/저장 실패 검사는 삭제하거나 낮추지 않았습니다.
- 보존된 3.13 소스 ZIP의 실제 저장 코드로 만든 합성 DB 전환 **13개 검사** 통과. 원본 여러 페이지·OCR·초기 검수·9개 업무·완료 시각·이력·사전·배차·휴지통이 유지됩니다. 자동 백업을 3.13 코드로 열고 이전 내용을 비교했습니다. 새 DB를 3.13이 거부하며, 전환 전에 열려 있던 이전 버전의 저장도 전체 롤백되는 것을 확인했습니다.
- 모의 백업 실패와 중간 열 추가 실패 시 이전 형식 유지, 이전 백업 원본 불변 복원, 새 규격/비고의 저장·수정·순서 변경·행 제거·검색·백업/복원·재시작·저장 실패·오래된 편집 충돌을 검증했습니다.
- 출고 1/10/20건, 창 1120×820 / 720×500 / 640×480, 100%·200% Qt 배율의 실제 Windows 창과 캡처를 확인했습니다. 핵심 정보는 접기에 들어가지 않으며 긴 내용은 스크롤로 접근합니다. 20개 긴 품목과 긴 특이사항의 겹침/가로 넘침도 자동 검사했습니다.
- 같은 최종 EXE를 개발 Python 경로 없이 별도 복사하여 아래 검사를 순차 수행했습니다. Windows 실제 배율 설정·물리 모니터 조합을 변경한 검사는 아닙니다.

| 최종 EXE 검증 묶음 | 100% / 200% 검사 수 |
|---|---|
| information | 82 + 재열기 3 / 82 + 재열기 3 |
| shipping-preview | 23 / 23 |
| ocr-liveness | 20 / 20 |
| destination-dictionary | 26 + 재열기 6 / 26 + 재열기 6 |
| destination | 20 + 재열기 5 / 20 + 재열기 5 |
| row-focus | 20 + 재열기 7 / 20 + 재열기 7 |
| rows | 21 + 재열기 4 / 21 + 재열기 4 |
| classification | 41 + 재열기 5 / 41 + 재열기 5 |
| daily | 29 + 재열기 7 / 29 + 재열기 7 |
| request | 27 + 재열기 13 / 27 + 재열기 13 |
| dictionary | 25 + 재열기 7 / 25 + 재열기 7 |
| shipping | 85 / 85 |
| filter | 31 + 재열기 7 / 31 + 재열기 7 |

- 기존 UniOCR의 PDF/JPG/PNG, 선택·원문 복사·부분 복사·숫자 비교·캡처·전역 단축키·트레이·설정·단일 실행 등 별도 회귀 **443개**를 최종 EXE에서 통과했습니다. 이 PC의 동일 배율 모니터 3대에서 경계를 넘는 캡처도 확인했습니다. 물리 혼합 DPI는 확인하지 않았습니다.
- Python 구문 분석과 기존 잠금 의존성/로컬 OCR 모델 검사를 통과했습니다. 기존 EXE/ZIP 등 **102개**, 단독 UniOCR RC3, 사용자 단축키 설정·자동 실행 설정의 지문이 그대로입니다.

## 유지한 것과 제한

일력의 날짜 규칙·집계, 등록/수정, OCR 엔진/모델/분류, 원문 복사, 숫자 규칙, 긴급/취소/완료, 일정/메모 이력, 휴지통/복구와 통합 검색은 유지했습니다. 실제 업무 DB는 열지 않았으므로 실제 DB 전환 완료라고 보고하지 않습니다. 사용자가 3.14를 처음 실행할 때 자동 백업 후 전환됩니다. 이전 EXE로 돌아갈 때는 전환 전 백업이 필요합니다. [사용 및 복구 안내](INFORMATION-3.14-GUIDE.txt).

다른 PC와 물리 혼합 DPI·다른 모니터 배치, Windows 재부팅, 전원 중단·실제 디스크 고장, 업무 전 과정 및 전체 OCR 문자 정확도는 미검증입니다. Python GUI 검사 중 기존부터 관찰된 Windows 진단 `0x8001010d`가 출력되었으나 이번 전체 검사와 EXE 검사는 정상 종료했습니다. 이 진단의 원인을 이번 UI 변경에서 해결했다고 주장하지 않습니다.

변경 소스: README.txt, app.py, assets\ShippingHelper.version, classification_verification.py, destination_verification.py, product_version.py, row_verification.py, shipping_app.py, shipping_store.py, shipping_ui.py, shipping_verification.py, shipping_widgets.py, tests\test_classification_review.py, tests\test_compact_shipping.py, tests\test_daily_intake.py, tests\test_dispatch_plan.py, tests\test_request_split.py, tests\test_request_storage.py, tests\test_shipping_redesign.py, tests\test_shipping_store.py, tests\test_visual_refresh.py, tests\test_workflow_focus.py. 추가: information_verification.py, tests\test_information_ui.py.

EXE SHA256: `affb610efb72127676e59b5d1a2b2d316d287792e5bfc64f214ce1de4367e9b2`.
